"""Known-answer test of the whole harness, and a power analysis.

A simulated forecaster stands in for the LLM. It sees the true answer and
reports noisy, deliberately miscalibrated beliefs with parameters we choose,
so we know what the analysis *should* find. If the pipeline cannot recover
planted effects here, its verdict on a real LLM means nothing.

    python scripts/synthetic_study.py --fermi-dir ../fermi --out results/synthetic

What this can and cannot show: the simulated forecaster is lognormal with one
constant overconfidence factor, so the two-parameter recalibration is exactly
the right fix for it. A real model's miscalibration varies from item to item.
Scenarios A, C and D share the same random draws on purpose (only the stated
spreads differ), so their H1 numbers are one draw seen three times, not three
confirmations. The false-positive rate comes from the replicated runs in
`power`, not from the scenarios.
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
from run_eval import labels_of, load_items, run  # noqa: E402
from vmc.backends import ScriptedBackend  # noqa: E402
from vmc.recalibrate import GRID, apply_affine, crps_from_grids, fit_affine  # noqa: E402

P5 = np.array([0.05, 0.25, 0.5, 0.75, 0.95])


def _q5(median_log10: float, sd_log10: float) -> dict:
    return {str(int(p * 100)): float(10 ** (median_log10 + sd_log10 * norm.ppf(p))) for p in P5}


class SimForecaster:
    """err_direct: true sd (log10) of the direct median error.
    gain: VMC error sd = gain * err_direct (gain < 1 means decomposition helps).
    c_direct / c_factor: stated spread / true spread (below 1 = overconfident).
    rho_true: correlation of factor errors; the forecaster claims rho_claimed.
    jitter: extra per-sample noise (drives ensemble disagreement); the same
    total amount for the direct and the decomposed answer.
    hard_share, hard_direct, hard_vmc, fail_hard: a share of items is "hard".
    On those the error sds are multiplied by hard_direct / hard_vmc, and the
    decomposition returns no usable reply with probability fail_hard."""

    def __init__(self, truth: dict, err_direct=0.6, gain=1.0, c_direct=0.5, c_factor=0.5,
                 rho_true=0.3, rho_claimed=0.0, k_factors=3, jitter=0.15,
                 hard_share=0.0, hard_direct=1.0, hard_vmc=1.0, fail_hard=0.0):
        args = dict(locals())
        args.pop("self")
        self.__dict__.update(args)

    def _rng(self, q, tag, idx=0):
        h = hashlib.sha256(f"{q}|{tag}|{idx}".encode()).digest()
        return np.random.default_rng(int.from_bytes(h[:8], "little"))

    def __call__(self, prompt: str, idx: int) -> str:
        q = re.search(r"Question: (.*)\n", prompt).group(1)
        ly = self.truth[q]
        sample = idx // 100  # elicit encodes sample_index * 100 + attempt
        hard = self.hard_share > 0 and self._rng(q, "hard").random() < self.hard_share
        jit = self.jitter * self._rng(q, "jit", sample).normal() if sample > 0 else 0.0
        if "by decomposition" in prompt:
            if hard and self._rng(q, "vmcfail").random() < self.fail_hard:
                return "I could not find a sensible decomposition for this one."  # every attempt, every sample
            k, sd = self.k_factors, self.gain * self.err_direct * (self.hard_vmc if hard else 1.0)
            # factor errors with pairwise correlation rho_true and total sd = sd
            rho = self.rho_true
            fsd = sd / np.sqrt(k + k * (k - 1) * rho)
            C = (1 - rho) * np.eye(k) + rho * np.ones((k, k))
            e = self._rng(q, "vmc").multivariate_normal(np.zeros(k), C) * fsd
            e = e + jit / k  # the k factors share the jitter, so the product moves by jit in total
            vars_ = [{"name": f"f{i}", "unit": "", "lower_bound": 0, "quantiles": _q5(ly / k + e[i], self.c_factor * fsd)}
                     for i in range(k)]
            corr = [{"a": f"f{i}", "b": f"f{j}", "spearman": self.rho_claimed}
                    for i in range(k) for j in range(i + 1, k)] if self.rho_claimed else []
            # own holistic answer: same median as the product, holistic (direct-style) overconfidence
            return json.dumps({"variables": vars_, "formula": " * ".join(f"f{i}" for i in range(k)),
                               "correlations": corr, "answer_quantiles": _q5(ly + e.sum(), self.c_direct * sd)})
        sd = self.err_direct * (self.hard_direct if hard else 1.0)
        med = ly + sd * self._rng(q, "dq").normal() + jit
        if "as quantiles" in prompt:
            return json.dumps({"quantiles": _q5(med, self.c_direct * sd)})
        return json.dumps({"estimate": float(10 ** med)})


SCENARIOS = {
    "A_null": dict(gain=1.0, c_direct=0.5, c_factor=0.5, rho_true=0.3, rho_claimed=0.0),
    "B_vmc_more_accurate": dict(gain=0.7, c_direct=0.5, c_factor=0.5, rho_true=0.3, rho_claimed=0.0),
    "C_tunnel_only": dict(gain=1.0, c_direct=0.35, c_factor=0.8, rho_true=0.3, rho_claimed=0.0),
    "D_correlation_known": dict(gain=1.0, c_direct=0.5, c_factor=0.5, rho_true=0.3, rho_claimed=0.3),
    # Adversarial pair. VMC is better on easy items and much worse on hard ones, so over all items
    # it is NOT better. In E it also fails on three quarters of the hard items: dropping those items
    # hides its losses. E_oracle is the same forecaster with no failures and shows the truth.
    "E_oracle_no_failures": dict(gain=0.7, hard_share=0.35, hard_direct=1.5, hard_vmc=4.3, fail_hard=0.0),
    "E_selective_failure": dict(gain=0.7, hard_share=0.35, hard_direct=1.5, hard_vmc=4.3, fail_hard=0.75),
}

EXPECT = {
    "A_null": "H1 null (CI covers 0). Raw cov90 well below 0.90 for both; recalibrated near 0.90. H3 = 0 exactly (no claimed correlation).",
    "B_vmc_more_accurate": "H1 negative (VMC better) with CI excluding 0.",
    "C_tunnel_only": "S1 positive: VMC's raw 90% coverage is far above direct's, only because it states a wider spread. H2 (raw CRPS) leans negative for the same reason. H1 (recalibrated) near 0: the advantage is gone once both are recalibrated. H6 near 0 (same medians, only spread differs).",
    "D_correlation_known": "H3 negative: honoring the true correlation widens VMC toward calibration and lowers raw CRPS.",
    "E_oracle_no_failures": "H1 positive (VMC worse over all items). This is the truth that scenario E must not hide.",
    "E_selective_failure": "H1 over all items must NOT say VMC is better. The complete-case reading drops the hard items VMC failed on and is expected to lean the wrong way; the report must mark H1 as not robust or as worse.",
}


POWER_RUNS = {
    "power_independent_errors": dict(rho=0.0),
    "power_correlated_errors": dict(rho=0.7),
    "power_with_30pct_bad_labels_independent": dict(rho=0.0, bad_share=0.30),
    "power_with_30pct_bad_labels_correlated": dict(rho=0.7, bad_share=0.30),
}


def power(truth_ly: np.ndarray, gains=(1.0, 0.9, 0.8, 0.7), n_test=326, n_cal=110, reps=200,
          err=0.6, c=0.5, rho=0.0, bad_share=0.0, seed=0):
    """Replicated H1 runs on grids directly (no backend): how often the 95%
    interval lies below 0 ("VMC works") or above 0, for a planted accuracy
    gain. gain = 1.0 is the null, so its two rates are the false-positive
    rates. rho is the correlation between the two methods' errors on the same
    item. bad_share plants gross label errors (2 to 40 orders of magnitude,
    either sign) to show what an unaudited answer key does to the test."""
    rng = np.random.default_rng(seed)
    out = {}
    z = norm.ppf(GRID)
    for g in gains:
        below = above = 0
        crps_direct, scale_direct = [], []
        for _ in range(reps):
            n = n_cal + n_test
            y_true = rng.choice(truth_ly, n)
            e_d = rng.normal(0, 1, n)
            e_v = rho * e_d + np.sqrt(1 - rho**2) * rng.normal(0, 1, n)
            md, mv = y_true + err * e_d, y_true + err * g * e_v
            wrong = rng.random(n) < bad_share
            y = np.where(wrong, y_true + np.clip(np.exp(rng.normal(np.log(5), 0.9, n)), 2, 40) * rng.choice([-1, 1], n), y_true)
            Gd = md[:, None] + c * err * z[None, :]
            Gv = mv[:, None] + c * err * g * z[None, :]
            fits = [fit_affine(G[:n_cal], y[:n_cal]) for G in (Gd, Gv)]
            cr = [crps_from_grids(np.stack([apply_affine(g, *f) for g in G[n_cal:]]), y[n_cal:])
                  for G, f in zip((Gd, Gv), fits)]
            d = cr[1] - cr[0]
            se = d.std(ddof=1) / np.sqrt(n_test)
            below += (d.mean() + 1.96 * se) < 0
            above += (d.mean() - 1.96 * se) > 0
            crps_direct.append(cr[0].mean())
            scale_direct.append(fits[0][1])
        out[f"gain={g}"] = {"ci_below_0": below / reps, "ci_above_0": above / reps,
                            "mean_crps_direct": round(float(np.mean(crps_direct)), 3),
                            "median_fitted_scale_direct": round(float(np.median(scale_direct)), 2)}
    return {"settings": {"n_cal": n_cal, "n_test": n_test, "reps": reps, "err_sd": err, "stated_over_true_spread": c,
                         "error_correlation": rho, "bad_label_share": bad_share}, "results": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fermi-dir", required=True)
    ap.add_argument("--out", default=str(ROOT / "results/synthetic"))
    ap.add_argument("--skip-power", action="store_true")
    ap.add_argument("--skip-scenarios", action="store_true")
    ap.add_argument("--from-saved", action="store_true", help="re-score saved scenario forecasts")
    ap.add_argument("--power-reps", type=int, default=400)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    items = load_items(a.fermi_dir)
    labels = labels_of(items)
    truth = {it["question"]: np.log10(it["y"]) for it in items}
    assert len(truth) == len(items), "two items share a question text"
    n_cal = sum(it["split"] == "calibration" for it in items)
    n_test = sum(it["split"] == "test" for it in items)
    prev = out / "summary.json"
    # a partial run (--skip-...) keeps the other half, but never a key this script does not write
    known = set(SCENARIOS) | set(POWER_RUNS)
    summary = {k: v for k, v in json.loads(prev.read_text()).items() if k in known} if prev.exists() else {}
    if not a.skip_scenarios:
        for name, params in SCENARIOS.items():
            saved = out / f"forecasts_{name}.jsonl"
            if a.from_saved:  # re-score forecasts written by an earlier run instead of simulating again
                rows = [json.loads(x) for x in saved.read_text().splitlines()[1:]]
            else:
                be = ScriptedBackend(SimForecaster(truth, **params), name=f"sim:{name}")
                rows = run(items, be, k=5, workers=1, out_path=saved, progress=False)
            meta = {"backend": f"sim:{name}", "prompt_version": "synthetic", "k": 5, "n_items": len(items)}
            o = analyze(meta, json.loads(json.dumps(rows)), labels=labels)
            (out / f"report_{name}.md").write_text(f"Expected: {EXPECT[name]}\n\n" + to_markdown(o))
            summary[name] = {"expected": EXPECT[name], "params": params,
                             "contrasts": {c["contrast"].split(":")[0]: [round(c["mean_diff_a_minus_b"], 4),
                                                                          [round(x, 4) for x in c["ci95"]]]
                                           for c in o["contrasts"]},
                             "h1_verdict": o["h1"]["verdict"], "h1_robust": o["h1"]["robust"],
                             "h1_readings": {k: [round(v["mean_diff"], 4), [round(x, 4) for x in v["ci95"]], v["n"], v["verdict"]]
                                             for k, v in o["h1"]["readings"].items()},
                             "failure_rate_vmc": round(o["failure_rate"]["vmc"], 3),
                             "cov90_raw": {m: round(o["table"][m]["cov90"], 3) for m in ("dq", "vmc", "vmc_ind")},
                             "cov90_recal": {m: round(o["table"][m + "+recal"]["cov90"], 3) for m in ("dq", "vmc")}}
            print(name, json.dumps(summary[name], indent=1), flush=True)
            (out / "summary.json").write_text(json.dumps(summary, indent=1))
    if not a.skip_power:
        ly = np.array(list(truth.values()))
        for key, kw in POWER_RUNS.items():
            summary[key] = power(ly, n_test=n_test, n_cal=n_cal, reps=a.power_reps, **kw)
            print(key, json.dumps(summary[key]), flush=True)
            (out / "summary.json").write_text(json.dumps(summary, indent=1))
    (out / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
