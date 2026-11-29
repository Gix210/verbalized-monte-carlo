"""Collect forecasts for every preregistered method on the frozen items.

    python eval/run_eval.py --fermi-dir ../fermi --backend anthropic:claude-sonnet-5-5 \
        --cache results/cache_sonnet.jsonl --out results/forecasts_sonnet.jsonl

Re-running with the same --cache makes no API calls. Methods (see
PREREGISTRATION.md):
  point      direct point estimate, one sample
  dq         direct 5-quantile elicitation, one sample, metalog fit
  dq_pw      same reply as dq, piecewise (normal-score) tails
  dq_ens     k further direct elicitations, linear pool
  vmc        decomposition, one sample, Gaussian copula with elicited correlations
  vmc_ind    same reply as vmc, inputs forced independent
  vmc_self   same reply as vmc, the model's own quantiles for the answer (no simulation)
  vmc_pw     same reply as vmc, piecewise tails
  vmc_ens    k further decompositions, linear pool

The output holds item ids and forecasts only: no question text and no answers.
The analysis re-reads the answers from the raw dataset by id.
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from audit_fermi import load_raw, question_hash, split_answer  # noqa: E402
from vmc.backends import BudgetExceeded, make_backend  # noqa: E402
from vmc.elicit import decomposed, direct_point, direct_quantiles, pool_grids  # noqa: E402
from vmc.prompts import PROMPT_VERSION  # noqa: E402
from vmc.recalibrate import GRID  # noqa: E402

METHODS = ["point", "dq", "dq_pw", "dq_ens", "vmc", "vmc_ind", "vmc_self", "vmc_pw", "vmc_ens"]
FROZEN = ROOT / "data/frozen_items.json"
AUDIT = ROOT / "data/fermi_audit.json"
_MED = int(np.argmin(np.abs(GRID - 0.5)))


def load_items(fermi_dir: str, frozen_path: str | Path = FROZEN, audit_path: str | Path = AUDIT,
               holdout: str | None = None) -> list[dict]:
    """The frozen items with their text and answers attached from the raw
    dataset. The list of ids is a committed file (scripts/freeze_items.py), so
    the selection does not depend on a random-number generator or its version.
    Each question is checked against the hash recorded at audit time."""
    frozen = json.loads(Path(frozen_path).read_text())
    audit = {r["id"]: r for r in json.loads(Path(audit_path).read_text())}
    raw = load_raw(fermi_dir)
    items = []
    for it in frozen["items"]:
        k, a = it["id"], audit[it["id"]]
        if question_hash(raw[k]["question"]) != a["qhash"]:
            raise SystemExit(f"{k}: the raw dataset differs from the one that was audited")
        items.append({"id": k, "split": it["split"], "question": raw[k]["question"], "unit": a["unit"],
                      "y": split_answer(raw[k]["answer"])[0], "n_facts": a["n_facts"],
                      "suspect": bool(it.get("suspect", False))})
    if holdout:
        for j, h in enumerate(json.loads(Path(holdout).read_text())):
            items.append({"id": f"holdout:{j}", "split": "holdout", "question": h["question"],
                          "unit": h.get("unit", ""), "y": float(h["answer"]), "n_facts": h.get("n_facts", -1),
                          "suspect": False})
    return items


def labels_of(items: list[dict]) -> dict[str, float]:
    return {it["id"]: it["y"] for it in items}


def forecast_item(item: dict, backend, k: int) -> dict:
    q, u = item["question"], item["unit"]
    out = {}

    def failed(r, why=None):
        return {"ok": False, "errors": list(r.get("errors", [])) + ([why] if why else []), "attempts": r.get("attempts")}

    def entry(grid, r, **more):
        return {"ok": True, "grid": np.asarray(grid).round(6).tolist(), "errors": list(r["errors"]),
                "attempts": r["attempts"], **more}

    r = direct_point(backend, q, u)
    out["point"] = ({"ok": True, "point": r["point"], "errors": r["errors"], "attempts": r["attempts"]}
                    if r["ok"] else failed(r))

    d = direct_quantiles(backend, q, u, also_piecewise=True)
    if d["ok"]:
        out["dq"] = entry(d["grid"], d, point=d["point"], repairs=d["repairs"])
        out["dq_pw"] = entry(d["grid_pw"], d, repairs=d["repairs"])
    else:
        out["dq"], out["dq_pw"] = failed(d), failed(d)

    v = decomposed(backend, q, u, also_piecewise=True)
    if v["ok"]:
        model = {key: val for key, val in v["model"].items() if key != "question"}  # no dataset text in outputs
        out["vmc"] = entry(v["grid"], v, point=v["point"], repairs=v["repairs"], warnings=v["warnings"],
                           drop_share=v["drop_share"], model=model, sim=v["sim"])
        for name, key, err in (("vmc_ind", "grid_independent", "independent_error"),
                               ("vmc_self", "grid_self", "self_error"), ("vmc_pw", "grid_pw", "pw_error")):
            out[name] = entry(v[key], v) if v[key] is not None else failed(v, v[err])
    else:
        for name in ("vmc", "vmc_ind", "vmc_self", "vmc_pw"):
            out[name] = failed(v, None if name == "vmc" else "decomposition failed")

    for name, fn in (("dq_ens", direct_quantiles), ("vmc_ens", decomposed)):
        members = [fn(backend, q, u, temperature=1.0, sample_index=i + 1) for i in range(k)]
        ok = [m for m in members if m["ok"]]
        if len(ok) >= max(1, k // 2):
            g = pool_grids([np.asarray(m["grid"]) for m in ok], "mixture")
            out[name] = {"ok": True, "grid": g.round(6).tolist(), "point": float(10 ** g[_MED]),
                         "members_ok": len(ok), "members": k, "errors": []}
        else:
            out[name] = {"ok": False, "members_ok": len(ok), "members": k,
                         "errors": [e for m in members for e in m["errors"]][:6]}
    return {"id": item["id"], "split": item["split"], "n_facts": item["n_facts"],
            "suspect": item.get("suspect", False), "forecasts": out}


def _git_head() -> str | None:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except Exception:
        return None


def run_meta(backend, k: int, n_items: int, frozen_path: str | Path | None = None) -> dict:
    meta = {"backend": backend.name, "config_key": getattr(backend, "config_key", ""),
            "prompt_version": PROMPT_VERSION, "k": k, "n_items": n_items,
            "temperature_supported": getattr(backend, "temperature_supported", None),
            "versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
            "code_commit": _git_head(), "written": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if frozen_path and Path(frozen_path).exists():
        meta["frozen_items_sha256"] = json.loads(Path(frozen_path).read_text())["meta"]["ids_sha256"]
    for extra in ("served_models", "usage"):
        if hasattr(backend, extra):
            meta[extra] = getattr(backend, extra)()
    return meta


def run(items, backend, k=5, workers=8, out_path=None, progress=True, frozen_path=None):
    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, r in enumerate(ex.map(lambda it: forecast_item(it, backend, k), items)):
            results.append(r)
            if progress and (i + 1) % 10 == 0:
                print(f"{i + 1}/{len(items)}", file=sys.stderr, flush=True)
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            f.write(json.dumps({"meta": run_meta(backend, k, len(items), frozen_path)}) + "\n")
            for r in results:
                f.write(json.dumps(r) + "\n")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fermi-dir", required=True)
    ap.add_argument("--frozen", default=str(FROZEN), help="frozen item list (ids only)")
    ap.add_argument("--audit", default=str(AUDIT))
    ap.add_argument("--backend", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--holdout", default=None, help="JSON list of {question, answer, unit} written after the model cutoff")
    ap.add_argument("--max-cost-usd", type=float, default=None, help="stop once the calls in the cache have cost this much")
    ap.add_argument("--price-in", type=float, default=2.0, help="USD per million input tokens, for --max-cost-usd")
    ap.add_argument("--price-out", type=float, default=10.0, help="USD per million output tokens, for --max-cost-usd")
    a = ap.parse_args()
    items = load_items(a.fermi_dir, a.frozen, a.audit, a.holdout)
    be = make_backend(a.backend, a.cache, a.max_cost_usd, a.price_in, a.price_out)
    try:
        run(items, be, a.k, a.workers, a.out, frozen_path=a.frozen)
    except BudgetExceeded as e:
        raise SystemExit(f"stopped: {e}. The replies so far are in the cache, and a rerun continues from there.")
    print(f"done: {len(items)} items, cache hits={getattr(be, 'hits', '?')} misses={getattr(be, 'misses', '?')}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
