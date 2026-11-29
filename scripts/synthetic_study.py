"""Known-answer test of the whole harness, and a power analysis.

A simulated forecaster stands in for the LLM. It sees the true answer and
reports noisy, deliberately miscalibrated beliefs with parameters we choose,
so we know what the analysis *should* find. If the pipeline cannot recover
planted effects here, its verdict on a real LLM means nothing.

    python scripts/synthetic_study.py --fermi-dir ../fermi --out results/synthetic
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from analyze import analyze, to_markdown  # noqa: E402
from run_eval import load_items, run  # noqa: E402
from vmc.backends import ScriptedBackend  # noqa: E402
from vmc.recalibrate import GRID, apply_affine, crps_from_grid, fit_affine  # noqa: E402

P5 = np.array([0.05, 0.25, 0.5, 0.75, 0.95])


class SimForecaster:
    """err_direct: true sd (log10) of the direct median error.
    gain: VMC error sd = gain * err_direct (gain < 1 means decomposition helps).
    c_direct / c_factor: stated spread / true spread (below 1 = overconfident).
    rho_true: correlation of factor errors; the forecaster claims rho_claimed.
    jitter: extra per-sample noise at T=1 (drives ensemble disagreement)."""

    def __init__(self, truth: dict, err_direct=0.6, gain=1.0, c_direct=0.5, c_factor=0.5,
                 rho_true=0.3, rho_claimed=0.0, k_factors=3, jitter=0.15, fail_rate=0.0):
        args = dict(locals())
        args.pop("self")
        self.__dict__.update(args)

    def _rng(self, q, tag, idx):
        h = hashlib.sha256(f"{q}|{tag}|{idx}".encode()).digest()
        return np.random.default_rng(int.from_bytes(h[:8], "little"))

    def __call__(self, prompt: str, idx: int) -> str:
        q = re.search(r"Question: (.*)\n", prompt).group(1)
        ly = self.truth[q]
        sample = idx // 100  # elicit._ask encodes sample_index * 100 + attempt
        if self._rng(q, "fail", idx).random() < self.fail_rate:
            return "I cannot answer that."
        jit = self.jitter * self._rng(q, "jit", sample).normal() if sample > 0 else 0.0
        if "by decomposition" in prompt:
            k, sd = self.k_factors, self.gain * self.err_direct
            # factor errors with pairwise correlation rho_true and total sd = sd
            rho = self.rho_true
            fsd = sd / np.sqrt(k + k * (k - 1) * rho)
            C = (1 - rho) * np.eye(k) + rho * np.ones((k, k))
            e = self._rng(q, "vmc", 0).multivariate_normal(np.zeros(k), C) * fsd
            e = e + jit / np.sqrt(k)
            vars_ = []
            for i in range(k):
                med = 10 ** (ly / k + e[i])
                s = self.c_factor * fsd * np.log(10)
                vars_.append({"name": f"f{i}", "unit": "", "lower_bound": 0,
                              "quantiles": {str(int(p * 100)): float(med * np.exp(s * norm.ppf(p))) for p in P5}})
            corr = [{"a": f"f{i}", "b": f"f{j}", "spearman": self.rho_claimed}
                    for i in range(k) for j in range(i + 1, k)] if self.rho_claimed else []
            # own holistic answer: same median as the product, holistic (direct-style) overconfidence
            med_all = 10 ** (ly + e.sum())
            s_all = self.c_direct * sd * np.log(10)
            aq = {str(int(p * 100)): float(med_all * np.exp(s_all * norm.ppf(p))) for p in P5}
            return json.dumps({"variables": vars_, "formula": " * ".join(f"f{i}" for i in range(k)),
                               "correlations": corr, "answer_quantiles": aq})
        e = self.err_direct * self._rng(q, "dq", 0).normal() + jit
        med = 10 ** (ly + e)
        if "as quantiles" in prompt:
            s = self.c_direct * self.err_direct * np.log(10)
            return json.dumps({"quantiles": {str(int(p * 100)): float(med * np.exp(s * norm.ppf(p))) for p in P5}})
        return json.dumps({"estimate": float(med)})


SCENARIOS = {
    "A_null": dict(gain=1.0, c_direct=0.5, c_factor=0.5, rho_true=0.3, rho_claimed=0.0),
    "B_vmc_more_accurate": dict(gain=0.7, c_direct=0.5, c_factor=0.5, rho_true=0.3, rho_claimed=0.0),
    "C_tunnel_only": dict(gain=1.0, c_direct=0.35, c_factor=0.8, rho_true=0.3, rho_claimed=0.0),
    "D_correlation_known": dict(gain=1.0, c_direct=0.5, c_factor=0.5, rho_true=0.3, rho_claimed=0.3),
}

EXPECT = {
    "A_null": "H1 null (CI covers 0). Raw cov90 well below 0.90 for both; recalibrated near 0.90. H3 = 0 exactly (no claimed correlation).",
    "B_vmc_more_accurate": "H1 negative (VMC better) with CI excluding 0.",
    "C_tunnel_only": "H2 (raw) negative: VMC better before recalibration only because it is less overconfident. H1 (recalibrated) near 0. H6 recalibrated near 0 (same medians, only spread differs).",
    "D_correlation_known": "H3 negative: honoring the true correlation widens VMC toward calibration and lowers raw CRPS.",
}


def power(truth_ly: np.ndarray, gains=(0.95, 0.9, 0.8, 0.7), n_tests=(100, 300), n_cal=150, reps=60,
          err=0.6, c=0.5, seed=0):
    """Fast power analysis for H1 on grids directly (no backend)."""
    rng = np.random.default_rng(seed)
    out = {}
    z = norm.ppf(GRID)
    for g in gains:
        for nt in n_tests:
            hits = 0
            for _ in range(reps):
                n = n_cal + nt
                y = rng.choice(truth_ly, n)
                md = y + rng.normal(0, err, n)
                mv = y + rng.normal(0, err * g, n)
                Gd = md[:, None] + c * err * z[None, :]
                Gv = mv[:, None] + c * err * g * z[None, :]
                fits = [fit_affine(G[:n_cal], y[:n_cal]) for G in (Gd, Gv)]
                cr = [np.array([crps_from_grid(apply_affine(G[i], *f), y[i]) for i in range(n_cal, n)])
                      for G, f in zip((Gd, Gv), fits)]
                d = cr[1] - cr[0]
                se = d.std(ddof=1) / np.sqrt(nt)
                hits += (d.mean() + 1.96 * se) < 0
            out[f"gain={g}, n_test={nt}"] = hits / reps
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fermi-dir", required=True)
    ap.add_argument("--out", default=str(ROOT / "results/synthetic"))
    ap.add_argument("--skip-power", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    items = load_items(a.fermi_dir, str(ROOT / "data/fermi_audit.json"), 150, 300, 20261128)
    truth = {it["question"]: np.log10(it["y"]) for it in items}
    prev = out / "summary.json"
    summary = {k: v for k, v in json.loads(prev.read_text()).items() if k.startswith("power")} if prev.exists() else {}
    for name, params in SCENARIOS.items():
        be = ScriptedBackend(SimForecaster(truth, **params), name=f"sim:{name}")
        rows = run(items, be, k=5, workers=1, out_path=out / f"forecasts_{name}.jsonl", progress=False)
        meta = {"backend": be.name, "prompt_version": "synthetic", "k": 5, "n_items": len(items)}
        o = analyze(meta, json.loads(json.dumps(rows)))
        (out / f"report_{name}.md").write_text(f"Expected: {EXPECT[name]}\n\n" + to_markdown(o))
        summary[name] = {"expected": EXPECT[name],
                         "contrasts": {c["contrast"].split(":")[0]: [round(c["mean_diff_a_minus_b"], 4),
                                                                      [round(x, 4) for x in c["ci95"]]]
                                       for c in o["contrasts"]},
                         "cov90_raw": {m: round(o["table"][m]["cov90"], 3) for m in ("dq", "vmc", "vmc_ind")},
                         "cov90_recal": {m: round(o["table"][m + "+recal"]["cov90"], 3) for m in ("dq", "vmc")}}
        print(name, json.dumps(summary[name], indent=1))
    if not a.skip_power:
        summary["power_H1"] = power(np.array(list(truth.values())))
        print("power", summary["power_H1"])
    (out / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
