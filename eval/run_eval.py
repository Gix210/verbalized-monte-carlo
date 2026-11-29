"""Collect forecasts for every preregistered method on the frozen items.

    python eval/run_eval.py --fermi-dir ../fermi --backend anthropic:claude-sonnet-5-5 \
        --cache results/cache_sonnet.jsonl --out results/forecasts_sonnet.jsonl

Re-running with the same --cache makes no API calls. Methods (see
PREREGISTRATION.md):
  point      direct point estimate, T=0
  dq         direct 5-quantile elicitation, T=0, metalog fit
  dq_pw      same reply as dq, piecewise (normal-score) tails
  dq_ens     k direct elicitations at T=1, linear pool
  vmc        decomposition at T=0, Gaussian copula with elicited correlations
  vmc_ind    same reply as vmc, inputs forced independent
  vmc_self   same reply as vmc, the model's own quantiles for the answer (no simulation)
  vmc_pw     same reply as vmc, piecewise tails
  vmc_ens    k decompositions at T=1, linear pool
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from audit_fermi import _quantity  # noqa: E402
from vmc.backends import make_backend  # noqa: E402
from vmc.elicit import decomposed, direct_point, direct_quantiles, pool_grids  # noqa: E402
from vmc.prompts import PROMPT_VERSION  # noqa: E402

METHODS = ["point", "dq", "dq_pw", "dq_ens", "vmc", "vmc_ind", "vmc_self", "vmc_pw", "vmc_ens"]


def load_items(fermi_dir: str, audit_path: str, n_cal: int, n_test: int, seed: int,
               holdout: str | None = None) -> list[dict]:
    """Frozen selection: audited 'consistent' + 'decomposable' items, sampled
    with a fixed seed from each frozen split. Changing seed, n_cal or n_test
    after seeing results is a protocol deviation."""
    audit = {r["id"]: r for r in json.loads(Path(audit_path).read_text())}
    raw = {}
    for split in ("train", "val", "test"):
        for i, it in enumerate(json.loads((Path(fermi_dir) / "data/realFP" / f"{split}_realfp.json").read_text())):
            raw[f"{split}:{i}"] = it
    rng = np.random.default_rng(seed)
    items = []
    for frozen, n in (("calibration", n_cal), ("test", n_test)):
        ids = sorted(k for k, a in audit.items()
                     if a["frozen_split"] == frozen and a["status"] == "consistent" and a["kind"] == "decomposable")
        pick = sorted(rng.choice(ids, size=min(n, len(ids)), replace=False).tolist())
        for k in pick:
            y = float(_quantity(raw[k]["answer"]).magnitude)
            items.append({"id": k, "split": frozen, "question": raw[k]["question"], "unit": audit[k]["unit"],
                          "y": y, "n_facts": audit[k]["n_facts"]})
    if holdout:
        for j, h in enumerate(json.loads(Path(holdout).read_text())):
            items.append({"id": f"holdout:{j}", "split": "holdout", "question": h["question"],
                          "unit": h.get("unit", ""), "y": float(h["answer"]), "n_facts": h.get("n_facts", -1)})
    return items


def forecast_item(item: dict, backend, k: int) -> dict:
    q, u = item["question"], item["unit"]
    out = {m: None for m in METHODS}

    def pack(r, key="grid"):
        if not r["ok"]:
            return {"ok": False, "errors": r["errors"]}
        g = r.get(key)
        return {"ok": True, "grid": None if g is None else np.asarray(g).round(6).tolist(),
                "point": r.get("point"), "repairs": r.get("repairs") or [], "errors": r["errors"]}

    out["point"] = pack(direct_point(backend, q, u))
    dq = direct_quantiles(backend, q, u)
    out["dq"] = pack(dq)
    out["dq_pw"] = pack(direct_quantiles(backend, q, u, fit_method="piecewise"))
    v = decomposed(backend, q, u)
    out["vmc"] = pack(v)
    out["vmc_ind"] = pack(v, "grid_independent")
    if v["ok"] and v.get("grid_self") is not None:
        out["vmc_self"] = pack(v, "grid_self")
    else:
        out["vmc_self"] = {"ok": False, "errors": v.get("errors", []) + [v.get("self_error") or "decomposition failed"]}
    out["vmc_pw"] = pack(decomposed(backend, q, u, fit_method="piecewise"))
    if v["ok"]:
        out["vmc"]["model"] = v["model"]
        out["vmc"]["sim"] = v["sim"]

    for name, fn in (("dq_ens", direct_quantiles), ("vmc_ens", decomposed)):
        members = [fn(backend, q, u, temperature=1.0, sample_index=i + 1) for i in range(k)]
        ok = [m for m in members if m["ok"]]
        if len(ok) >= max(1, k // 2):
            g = pool_grids([np.asarray(m["grid"]) for m in ok], "mixture")
            out[name] = {"ok": True, "grid": g.round(6).tolist(), "point": float(10 ** g[49]),
                         "members_ok": len(ok), "members": k, "errors": []}
        else:
            out[name] = {"ok": False, "members_ok": len(ok), "members": k,
                         "errors": [e for m in members for e in m["errors"]][:6]}
    return {**item, "forecasts": out}


def run(items, backend, k=5, workers=8, out_path=None, progress=True):
    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, r in enumerate(ex.map(lambda it: forecast_item(it, backend, k), items)):
            results.append(r)
            if progress and (i + 1) % 10 == 0:
                print(f"{i + 1}/{len(items)}", file=sys.stderr)
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            f.write(json.dumps({"meta": {"backend": backend.name, "prompt_version": PROMPT_VERSION,
                                         "k": k, "n_items": len(items),
                                         "temperature_supported": getattr(backend, "temperature_supported", None)}}) + "\n")
            for r in results:
                f.write(json.dumps(r) + "\n")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fermi-dir", required=True)
    ap.add_argument("--audit", default=str(ROOT / "data/fermi_audit.json"))
    ap.add_argument("--backend", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-cal", type=int, default=150)
    ap.add_argument("--n-test", type=int, default=300)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=20261128)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--holdout", default=None, help="JSON list of {question, answer, unit} written after the model cutoff")
    a = ap.parse_args()
    items = load_items(a.fermi_dir, a.audit, a.n_cal, a.n_test, a.seed, a.holdout)
    be = make_backend(a.backend, a.cache)
    run(items, be, a.k, a.workers, a.out)
    print(f"done: {len(items)} items, cache hits={getattr(be, 'hits', '?')} misses={getattr(be, 'misses', '?')}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
