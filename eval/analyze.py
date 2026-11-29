"""Score forecasts. Recalibration is fitted on the calibration split only and
applied to the test (and holdout) split.

    python eval/analyze.py results/forecasts_sonnet.jsonl --report results/report_sonnet.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vmc.recalibrate import (GRID, apply_affine, apply_cqr, crps_from_grid, fit_affine,  # noqa: E402
                             fit_cqr, interval)
from vmc.scoring import cooke_calibration, fp_score, interval_score, pit_histogram  # noqa: E402

DIST_METHODS = ["dq", "dq_pw", "dq_ens", "vmc", "vmc_ind", "vmc_self", "vmc_pw", "vmc_ens"]
I = {p: int(np.argmin(np.abs(GRID - p))) for p in (0.05, 0.25, 0.5, 0.75, 0.95)}

# Preregistered contrasts: (name, method_a, method_b, recalibrated?, metric)
CONTRASTS = [
    ("H1 primary: VMC vs direct, both recalibrated, CRPS", "vmc", "dq", True, "crps"),
    ("H2: VMC vs direct, raw, CRPS", "vmc", "dq", False, "crps"),
    ("H3: copula vs independence (same elicitation), raw, CRPS", "vmc", "vmc_ind", False, "crps"),
    ("H4: VMC ensemble vs VMC single, recalibrated, CRPS", "vmc_ens", "vmc", True, "crps"),
    ("H5: VMC ensemble vs direct ensemble, recalibrated, CRPS", "vmc_ens", "dq_ens", True, "crps"),
    ("H6: simulation vs model's own combination (same reply), recalibrated, CRPS", "vmc", "vmc_self", True, "crps"),
    ("S1: VMC vs direct, raw, 90% coverage", "vmc", "dq", False, "cov90"),
    ("S2: metalog vs piecewise tails (VMC), raw, CRPS", "vmc", "vmc_pw", False, "crps"),
]


def load(path):
    lines = Path(path).read_text().splitlines()
    meta = json.loads(lines[0])["meta"]
    return meta, [json.loads(x) for x in lines[1:]]


def per_item(grid: np.ndarray, y: float) -> dict:
    lo90, hi90 = interval(grid, 0.9)
    lo50, hi50 = interval(grid, 0.5)
    return {"crps": crps_from_grid(grid, y), "cov90": float(lo90 <= y <= hi90), "cov50": float(lo50 <= y <= hi50),
            "is90": interval_score(lo90, hi90, y, 0.1), "abs_err": abs(grid[I[0.5]] - y),
            "fp": fp_score(10 ** grid[I[0.5]], 10 ** y), "pit": float(np.interp(y, grid, GRID, left=0.0, right=1.0)),
            "width90": hi90 - lo90}


def holm(pvals):
    order = np.argsort(pvals)
    m = len(pvals)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * pvals[i]))
        adj[i] = run
    return adj


def paired_bootstrap(a: np.ndarray, b: np.ndarray, n_boot=10000, seed=0):
    d = a - b
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), size=(n_boot, len(d)))
    means = d[idx].mean(1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    p = 2 * min((means >= 0).mean(), (means <= 0).mean())
    return float(d.mean()), float(lo), float(hi), float(max(p, 1 / n_boot))


def analyze(meta, rows, eval_split="test"):
    out = {"meta": meta, "eval_split": eval_split}
    for r in rows:
        r["ly"] = float(np.log10(r["y"]))
    # failure rates, all splits
    out["failure_rate"] = {m: float(np.mean([not (r["forecasts"][m] or {}).get("ok") for r in rows]))
                           for m in ["point"] + DIST_METHODS}
    complete = [r for r in rows if all((r["forecasts"][m] or {}).get("ok") for m in DIST_METHODS + ["point"])]
    cal = [r for r in complete if r["split"] == "calibration"]
    ev = [r for r in complete if r["split"] == eval_split]
    out["n_complete"] = {"calibration": len(cal), eval_split: len(ev), "all_rows": len(rows)}
    if len(cal) < 20 or len(ev) < 20:
        out["error"] = "too few complete items to analyze"
        return out

    recal = {}
    for m in DIST_METHODS:
        G = np.array([r["forecasts"][m]["grid"] for r in cal])
        y = np.array([r["ly"] for r in cal])
        b, s = fit_affine(G, y)
        recal[m] = {"shift": b, "scale": s, "cqr90": fit_cqr(G, y, 0.9), "cqr50": fit_cqr(G, y, 0.5)}
    out["recalibration"] = recal

    scores = {}
    for m in DIST_METHODS:
        for rc in (False, True):
            rows_m = []
            for r in ev:
                g = np.array(r["forecasts"][m]["grid"])
                if rc:
                    g2 = apply_affine(g, recal[m]["shift"], recal[m]["scale"])
                    s = per_item(g2, r["ly"])
                    # interval coverage after recalibration uses CQR (guaranteed), not affine
                    lo, hi = apply_cqr(g, 0.9, recal[m]["cqr90"])
                    s["cov90"], s["width90"] = float(lo <= r["ly"] <= hi), hi - lo
                    lo, hi = apply_cqr(g, 0.5, recal[m]["cqr50"])
                    s["cov50"] = float(lo <= r["ly"] <= hi)
                    g = g2
                else:
                    s = per_item(g, r["ly"])
                s["q05"], s["q50"], s["q95"] = g[I[0.05]], g[I[0.5]], g[I[0.95]]
                s["n_facts"] = r["n_facts"]
                rows_m.append(s)
            scores[(m, rc)] = rows_m

    table = {}
    for (m, rc), rs in scores.items():
        arr = lambda k: np.array([x[k] for x in rs])
        ck = cooke_calibration(arr("q05"), arr("q50"), arr("q95"), np.array([r["ly"] for r in ev]))
        table[f"{m}{'+recal' if rc else ''}"] = {
            "crps_mean": arr("crps").mean(), "crps_median": float(np.median(arr("crps"))),
            "cov50": arr("cov50").mean(), "cov90": arr("cov90").mean(), "width90_log10": float(np.median(arr("width90"))),
            "interval_score90": arr("is90").mean(), "median_abs_log10_err": float(np.median(arr("abs_err"))),
            "fp_score": arr("fp").mean(), "cooke_calibration": ck["score"], "cooke_bins": ck["bin_freq"],
            "pit_hist": pit_histogram(arr("pit")),
        }
    pts = [r["forecasts"]["point"]["point"] for r in ev]
    table["point"] = {"fp_score": float(np.mean([fp_score(p, r["y"]) for p, r in zip(pts, ev)])),
                      "median_abs_log10_err": float(np.median([abs(np.log10(p) - r["ly"]) for p, r in zip(pts, ev)]))}
    out["table"] = table

    # memorization probe: near-exact point matches to the stated label
    exact = np.mean([abs(np.log10(p) - r["ly"]) < 0.005 for p, r in zip(pts, ev)])
    out["contamination_probe"] = {"point_within_1.2pct_of_label": float(exact)}

    res, pvals = [], []
    for name, a, b, rc, metric in CONTRASTS:
        A = np.array([x[metric] for x in scores[(a, rc)]])
        B = np.array([x[metric] for x in scores[(b, rc)]])
        mean, lo, hi, p = paired_bootstrap(A, B)
        res.append({"contrast": name, "a": a, "b": b, "recal": rc, "metric": metric,
                    "mean_diff_a_minus_b": mean, "ci95": [lo, hi], "p_boot": p})
        pvals.append(p)
    adj = holm(np.array(pvals[1:]))  # H1 is the single primary test, unadjusted
    for r_, pa in zip(res[1:], adj):
        r_["p_holm"] = float(pa)
    out["contrasts"] = res

    strata = {}
    for lab, f in (("2 facts", lambda n: n == 2), ("3 facts", lambda n: n == 3), ("4+ facts", lambda n: n >= 4)):
        A = [x["crps"] for x in scores[("vmc", True)] if f(x["n_facts"])]
        B = [x["crps"] for x in scores[("dq", True)] if f(x["n_facts"])]
        if len(A) >= 10:
            mean, lo, hi, p = paired_bootstrap(np.array(A), np.array(B))
            strata[lab] = {"n": len(A), "crps_diff_vmc_minus_dq_recal": mean, "ci95": [lo, hi]}
    out["strata_exploratory"] = strata
    return out


def to_markdown(o) -> str:
    if "error" in o:
        return f"# VMC eval\n\n{o['error']}\n\n{json.dumps(o, indent=1)}"
    L = [f"# VMC evaluation report", "",
         f"Backend `{o['meta']['backend']}`, prompt version `{o['meta']['prompt_version']}`, ensemble k={o['meta']['k']}.",
         f"Complete-case items: {o['n_complete']}. Scores are on log10 of the answer; lower CRPS is better.", "",
         "## Failure rates (share of items where the method produced no valid forecast)", ""]
    L += [f"- {m}: {v:.1%}" for m, v in o["failure_rate"].items()]
    L += ["", "## Scores on the evaluation split", "",
          "| method | CRPS mean | CRPS median | cov50 | cov90 | median 90% width | Cooke cal. | fp_score |",
          "|---|---|---|---|---|---|---|---|"]
    for m, t in o["table"].items():
        if m == "point":
            continue
        L.append(f"| {m} | {t['crps_mean']:.3f} | {t['crps_median']:.3f} | {t['cov50']:.2f} | {t['cov90']:.2f} | "
                 f"{t['width90_log10']:.2f} | {t['cooke_calibration']:.3g} | {t['fp_score']:.3f} |")
    p = o["table"]["point"]
    L += ["", f"Direct point estimate: fp_score {p['fp_score']:.3f}, median |log10 error| {p['median_abs_log10_err']:.3f}.",
          "", "Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit.", "",
          "## Preregistered contrasts (paired bootstrap, 10,000 resamples)", "",
          "| contrast | mean diff (a - b) | 95% CI | p | p (Holm) |", "|---|---|---|---|---|"]
    for c in o["contrasts"]:
        L.append(f"| {c['contrast']} | {c['mean_diff_a_minus_b']:+.4f} | [{c['ci95'][0]:+.4f}, {c['ci95'][1]:+.4f}] | "
                 f"{c['p_boot']:.4f} | {c.get('p_holm', float('nan')):.4f} |")
    L += ["", "Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table.",
          "", "## Recalibration fitted on the calibration split", ""]
    for m, r in o["recalibration"].items():
        L.append(f"- {m}: shift {r['shift']:+.2f}, scale x{r['scale']:.2f}, CQR90 pad {r['cqr90']:.2f}, CQR50 pad {r['cqr50']:.2f}")
    L += ["", "## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program", ""]
    for k, v in o["strata_exploratory"].items():
        L.append(f"- {k} (n={v['n']}): {v['crps_diff_vmc_minus_dq_recal']:+.4f} [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]")
    L += ["", "## Contamination probe", "",
          f"Share of direct point estimates within 1.2% of the stated label: {o['contamination_probe']['point_within_1.2pct_of_label']:.1%}. "
          "Fermi answers are rough, so a high share suggests the model has seen the dataset.", "",
          "## PIT histograms (10 bins, raw)", ""]
    for m in DIST_METHODS:
        L.append(f"- {m}: {o['table'][m]['pit_hist']}")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("forecasts")
    ap.add_argument("--report", required=True)
    ap.add_argument("--split", default="test", choices=["test", "holdout"])
    a = ap.parse_args()
    meta, rows = load(a.forecasts)
    o = analyze(meta, rows, a.split)
    Path(a.report).write_text(to_markdown(o))
    Path(a.report).with_suffix(".json").write_text(json.dumps(o, indent=1, default=float))
    print(to_markdown(o))


if __name__ == "__main__":
    main()
