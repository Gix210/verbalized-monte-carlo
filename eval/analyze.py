"""Score forecasts. Recalibration is fitted on the calibration split only and
applied to the test (and holdout) split.

    python eval/analyze.py results/forecasts_sonnet.jsonl --fermi-dir ../fermi \
        --report results/report_sonnet.md

Two populations are scored (PREREGISTRATION.md, amendment A2):
  all items      every evaluation item. A method with no valid forecast for an
                 item is scored there with the fallback forecast, so failing on
                 an item can never help a method. PRIMARY.
  complete case  only items where every method produced a valid forecast (the
                 rule as first registered). Reported as a sensitivity analysis.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vmc.recalibrate import (GRID, affine_at_bound, apply_affine, apply_cqr, crps_from_grid,  # noqa: E402
                             fit_affine, fit_cqr, interval)
from vmc.scoring import cooke_calibration, fp_score, interval_score, pit_histogram  # noqa: E402

DIST_METHODS = ["dq", "dq_pw", "dq_ens", "vmc", "vmc_ind", "vmc_self", "vmc_pw", "vmc_ens"]
ALL_METHODS = ["point"] + DIST_METHODS
I = {p: int(np.argmin(np.abs(GRID - p))) for p in (0.05, 0.25, 0.5, 0.75, 0.95)}
MIN_ITEMS = 20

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
H1 = CONTRASTS[0]
H1_PIECEWISE = ("H1 with piecewise tails on both sides", "vmc_pw", "dq_pw", True, "crps")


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
    """Mean of a - b with a percentile 95% interval and the matching two-sided
    p-value (the interval excludes 0 exactly when p < 0.05). Items are
    resampled; the recalibration fitted on the calibration split is held
    fixed, so the interval is conditional on that fit."""
    d = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), size=(n_boot, len(d)))
    means = d[idx].mean(1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    p = min(1.0, 2 * min((means >= 0).mean(), (means <= 0).mean()))
    return float(d.mean()), float(lo), float(hi), float(max(p, 1 / n_boot))


def _ok(r, m):
    return bool((r["forecasts"].get(m) or {}).get("ok"))


def _fit(cal_rows, m):
    G = np.array([r["forecasts"][m]["grid"] for r in cal_rows])
    y = np.array([r["ly"] for r in cal_rows])
    b, s = fit_affine(G, y)
    return {"shift": b, "scale": s, "cqr90": fit_cqr(G, y, 0.9), "cqr50": fit_cqr(G, y, 0.5),
            "n_fit": len(cal_rows), "at_bound": affine_at_bound(b, s)}


def climatology(cal_rows) -> np.ndarray:
    """The fallback forecast: the spread of the calibration answers themselves.
    It uses no model output, is the same for every method, and is what one
    could say about a question without reading it."""
    return np.quantile(np.array([r["ly"] for r in cal_rows]), GRID)


def score_population(cal, ev, mode: str):
    """Per-item scores for every method, raw and recalibrated.

    mode 'all': every item in `ev`; a missing forecast gets the climatology
    fallback (never recalibrated; it is built from the calibration answers).
    Each method's recalibration is fitted on the calibration items where that
    method produced a forecast.
    mode 'complete': only items where every method produced a forecast."""
    if mode == "complete":
        cal = [r for r in cal if all(_ok(r, m) for m in ALL_METHODS)]
        ev = [r for r in ev if all(_ok(r, m) for m in ALL_METHODS)]
    out = {"mode": mode, "n": {"calibration": len(cal), "eval": len(ev)}}
    if len(cal) < MIN_ITEMS or len(ev) < MIN_ITEMS:
        out["error"] = "too few items to analyze"
        return out
    clim = climatology(cal)
    recal, scores = {}, {}
    for m in DIST_METHODS:
        fit_rows = [r for r in cal if _ok(r, m)]
        if len(fit_rows) < MIN_ITEMS:
            out["error"] = f"too few calibration forecasts for {m}"
            return out
        recal[m] = _fit(fit_rows, m)
        for rc in (False, True):
            rows_m = []
            for r in ev:
                if _ok(r, m):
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
                    s["imputed"] = False
                else:
                    g = clim
                    s = per_item(g, r["ly"])
                    s["imputed"] = True
                s["q05"], s["q50"], s["q95"] = g[I[0.05]], g[I[0.5]], g[I[0.95]]
                s["n_facts"], s["ly"] = r["n_facts"], r["ly"]
                rows_m.append(s)
            scores[(m, rc)] = rows_m
    table = {}
    yv = np.array([r["ly"] for r in ev])
    for (m, rc), rs in scores.items():
        arr = lambda k: np.array([x[k] for x in rs])
        ck = cooke_calibration(arr("q05"), arr("q50"), arr("q95"), yv)
        table[f"{m}{'+recal' if rc else ''}"] = {
            "crps_mean": arr("crps").mean(), "crps_median": float(np.median(arr("crps"))),
            "cov50": arr("cov50").mean(), "cov90": arr("cov90").mean(), "width90_log10": float(np.median(arr("width90"))),
            "interval_score90": arr("is90").mean(), "median_abs_log10_err": float(np.median(arr("abs_err"))),
            "fp_score": arr("fp").mean(), "cooke_calibration": ck["score"], "cooke_bins": ck["bin_freq"],
            "pit_hist": pit_histogram(arr("pit")), "imputed": int(arr("imputed").sum()),
        }
    pts = [r["forecasts"]["point"]["point"] if _ok(r, "point") else float(10 ** clim[I[0.5]]) for r in ev]
    table["point"] = {"fp_score": float(np.mean([fp_score(p, r["y"]) for p, r in zip(pts, ev)])),
                      "median_abs_log10_err": float(np.median([abs(np.log10(p) - r["ly"]) for p, r in zip(pts, ev)])),
                      "imputed": int(sum(not _ok(r, "point") for r in ev))}
    out.update(recalibration=recal, scores=scores, table=table, climatology_width90=float(clim[I[0.95]] - clim[I[0.05]]),
               ev=ev)
    return out


def contrast(scores, spec, keep=None, n_boot=10000):
    name, a, b, rc, metric = spec
    A = np.array([x[metric] for x in scores[(a, rc)]])
    B = np.array([x[metric] for x in scores[(b, rc)]])
    if keep is not None:
        A, B = A[keep], B[keep]
    mean, lo, hi, p = paired_bootstrap(A, B, n_boot)
    return {"contrast": name, "a": a, "b": b, "recal": rc, "metric": metric, "n": int(len(A)),
            "mean_diff_a_minus_b": mean, "ci95": [lo, hi], "p_boot": p}


def verdict(c) -> str:
    """Read mechanically from the interval; written before any data existed."""
    lo, hi = c["ci95"]
    if hi < 0:
        return "a better"
    if lo > 0:
        return "a worse"
    return "no difference detected"


def _sig_digits(y: float) -> int:
    return len(f"{y:.5e}".split("e")[0].replace(".", "").rstrip("0")) or 1


def diagnostics(rows) -> dict:
    """What the pipeline did to the replies, per method, over all items."""
    d = {}
    for m in ALL_METHODS:
        f = [r["forecasts"].get(m) or {} for r in rows]
        ok = [x for x in f if x.get("ok")]
        d[m] = {"failure_rate": 1 - len(ok) / max(len(f), 1),
                "second_attempt": float(np.mean([(x.get("attempts") or 1) > 1 for x in f])) if f else 0.0,
                "repaired": float(np.mean([bool(x.get("repairs")) for x in ok])) if ok else 0.0}
    v = [r["forecasts"]["vmc"] for r in rows if _ok(r, "vmc")]
    if v:
        drop = np.array([x.get("drop_share") or 0.0 for x in v])
        d["vmc"].update({"draws_dropped_mean": float(drop.mean()), "items_with_over_1pct_dropped": float((drop > 0.01).mean()),
                         "correlation_matrix_repaired": float(np.mean([bool((x.get("sim") or {}).get("correlation_repaired")) for x in v])),
                         "with_warnings": float(np.mean([bool(x.get("warnings")) for x in v])),
                         "claims_a_correlation": float(np.mean([any(abs(c) > 0 for row in (x.get("model") or {}).get("spearman", [])
                                                                    for i, c in enumerate(row) if c != 1.0) for x in v]))})
    for m in ("dq_ens", "vmc_ens"):
        mo = [(r["forecasts"].get(m) or {}).get("members_ok") for r in rows]
        mo = [x for x in mo if x is not None]
        if mo:
            d[m]["members_ok_mean"] = float(np.mean(mo))
    return d


def analyze(meta, rows, eval_split="test", labels: dict | None = None, n_boot=10000):
    """`labels` maps item id to the true answer; rows that already carry `y`
    (the synthetic study) do not need it."""
    out = {"meta": meta, "eval_split": eval_split}
    for r in rows:
        if "y" not in r:
            r["y"] = labels[r["id"]]
        r["ly"] = float(np.log10(r["y"]))
    cal = [r for r in rows if r["split"] == "calibration"]
    ev = [r for r in rows if r["split"] == eval_split]
    out["n_items"] = {"calibration": len(cal), eval_split: len(ev)}
    out["failure_rate"] = {m: float(np.mean([not _ok(r, m) for r in rows])) for m in ALL_METHODS}
    out["failure_rate_by_split"] = {s: {m: float(np.mean([not _ok(r, m) for r in rs])) for m in ALL_METHODS}
                                    for s, rs in (("calibration", cal), (eval_split, ev)) if rs}
    out["diagnostics"] = diagnostics(rows)

    main = score_population(cal, ev, "all")
    if "error" in main:
        out["error"] = main["error"]
        return out
    cc = score_population(cal, ev, "complete")
    out["n_complete"] = {"calibration": cc["n"]["calibration"], eval_split: cc["n"]["eval"], "all_rows": len(rows)}
    out["recalibration"] = main["recalibration"]
    out["table"] = main["table"]
    out["climatology_width90_log10"] = main["climatology_width90"]

    res = [contrast(main["scores"], c, n_boot=n_boot) for c in CONTRASTS]
    adj = holm(np.array([r["p_boot"] for r in res[1:]]))  # H1 is the single primary test, unadjusted
    for r_, pa in zip(res[1:], adj):
        r_["p_holm"] = float(pa)
    if "error" not in cc:
        out["table_complete_case"] = cc["table"]
        for r_, c in zip(res, CONTRASTS):
            k = contrast(cc["scores"], c, n_boot=n_boot)
            r_["complete_case"] = {"n": k["n"], "mean_diff_a_minus_b": k["mean_diff_a_minus_b"], "ci95": k["ci95"]}
    out["contrasts"] = res

    # H1 under every preregistered reading; the headline is `all items`
    h1 = {"all items (primary)": res[0]}
    both = np.array([not (x["imputed"] or z["imputed"]) for x, z in zip(main["scores"][("vmc", True)], main["scores"][("dq", True)])])
    if both.sum() >= MIN_ITEMS:
        h1["items where both methods answered"] = contrast(main["scores"], H1, keep=both, n_boot=n_boot)
    if "error" not in cc:
        h1["complete case (rule as first registered)"] = contrast(cc["scores"], H1, n_boot=n_boot)
    h1["piecewise tails on both sides"] = contrast(main["scores"], H1_PIECEWISE, n_boot=n_boot)
    if any(r.get("suspect") for r in rows):
        ns = score_population([r for r in cal if not r.get("suspect")], [r for r in ev if not r.get("suspect")], "all")
        if "error" not in ns:
            h1["without suspect labels"] = contrast(ns["scores"], H1, n_boot=n_boot)
    d = np.array([x["crps"] for x in main["scores"][("vmc", True)]]) - np.array([x["crps"] for x in main["scores"][("dq", True)]])
    wins, losses = int((d < 0).sum()), int((d > 0).sum())
    rng = np.random.default_rng(0)
    med = np.median(d[rng.integers(0, len(d), size=(n_boot, len(d)))], axis=1)
    out["h1"] = {"readings": {k: {"n": v["n"], "mean_diff": v["mean_diff_a_minus_b"], "ci95": v["ci95"],
                                  "verdict": verdict(v)} for k, v in h1.items()},
                 "vmc_better_on": wins, "direct_better_on": losses, "ties": int((d == 0).sum()),
                 "sign_test_p": float(binomtest(wins, wins + losses, 0.5).pvalue) if wins + losses else 1.0,
                 "median_diff": float(np.median(d)), "median_diff_ci95": [float(x) for x in np.quantile(med, [0.025, 0.975])]}
    out["per_item_h1"] = [{"id": r.get("id"), "crps_vmc_recal": round(x["crps"], 5), "crps_dq_recal": round(z["crps"], 5),
                           "vmc_fallback": x["imputed"], "dq_fallback": z["imputed"]}
                          for r, x, z in zip(main["ev"], main["scores"][("vmc", True)], main["scores"][("dq", True)])]
    vs = {v["verdict"] for v in out["h1"]["readings"].values()}
    out["h1"]["verdict"] = out["h1"]["readings"]["all items (primary)"]["verdict"]
    out["h1"]["robust"] = len(vs) == 1

    # memorization probe: near-exact point matches to the stated label, split by how round the label is
    pr = [(r["forecasts"]["point"]["point"], r) for r in ev if _ok(r, "point")]
    hit = lambda sel: float(np.mean([abs(np.log10(p) - r["ly"]) < 0.005 for p, r in sel])) if sel else float("nan")
    out["contamination_probe"] = {
        "point_within_1.2pct_of_label": hit(pr),
        "labels_with_3plus_digits": {"n": sum(_sig_digits(r["y"]) >= 3 for _, r in pr),
                                     "share_matched": hit([(p, r) for p, r in pr if _sig_digits(r["y"]) >= 3])},
        "labels_with_1_or_2_digits": {"n": sum(_sig_digits(r["y"]) < 3 for _, r in pr),
                                      "share_matched": hit([(p, r) for p, r in pr if _sig_digits(r["y"]) < 3])}}

    strata = {}
    for lab, f in (("2 facts", lambda n: n == 2), ("3 facts", lambda n: n == 3), ("4+ facts", lambda n: n >= 4)):
        keep = np.array([f(x["n_facts"]) for x in main["scores"][("vmc", True)]])
        if keep.sum() >= 10:
            k = contrast(main["scores"], H1, keep=keep, n_boot=n_boot)
            strata[lab] = {"n": k["n"], "crps_diff_vmc_minus_dq_recal": k["mean_diff_a_minus_b"], "ci95": k["ci95"]}
    out["strata_exploratory"] = strata
    return out


_PLAIN = {"a better": "VMC is better than direct elicitation", "a worse": "VMC is worse than direct elicitation",
          "no difference detected": "no difference detected between VMC and direct elicitation"}


def to_markdown(o) -> str:
    if "error" in o:
        return f"# VMC eval\n\n{o['error']}\n\n{json.dumps({k: v for k, v in o.items() if k != 'meta'}, indent=1, default=float)}"
    es = o["eval_split"]
    h = o["h1"]
    p = h["readings"]["all items (primary)"]
    L = ["# VMC evaluation report", "",
         f"Backend `{o['meta']['backend']}`, prompt version `{o['meta']['prompt_version']}`, ensemble k={o['meta']['k']}.",
         f"Items: {o['n_items']['calibration']} calibration, {o['n_items'][es]} {es}. "
         "Scores are on log10 of the answer; lower CRPS is better.", "",
         "## Primary result (H1)", "",
         f"**{_PLAIN[h['verdict']]}** after recalibrating both: mean CRPS difference (VMC minus direct) "
         f"{p['mean_diff']:+.4f}, 95% CI [{p['ci95'][0]:+.4f}, {p['ci95'][1]:+.4f}], n={p['n']}. "
         "Negative favors VMC. The rule fixed in advance: VMC \"works\" only if this whole interval is below 0.", "",
         ("Every other reading below gives the same verdict." if h["robust"] else
          "**Not robust.** These readings give a different verdict: "
          + "; ".join(k for k, v in h["readings"].items() if v["verdict"] != h["verdict"])
          + ". When the readings that drop failed forecasts disagree with the primary one, the result depends on how "
            "often a method fails, not only on how good its forecasts are."), "",
         "| reading of H1 | n | mean diff | 95% CI | verdict |", "|---|---|---|---|---|"]
    for k, v in h["readings"].items():
        L.append(f"| {k} | {v['n']} | {v['mean_diff']:+.4f} | [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}] | "
                 f"{_PLAIN[v['verdict']].replace(' than direct elicitation', '').replace(' between VMC and direct elicitation', '')} |")
    L += ["", f"Item by item: VMC scored better on {h['vmc_better_on']}, direct on {h['direct_better_on']}, ties {h['ties']} "
              f"(sign test p = {h['sign_test_p']:.4f}). Median difference {h['median_diff']:+.4f} "
              f"[{h['median_diff_ci95'][0]:+.4f}, {h['median_diff_ci95'][1]:+.4f}].", "",
          "## Failure rates (share of items where the method produced no valid forecast)", "",
          "A failed forecast is scored with the fallback (the spread of the calibration answers, 90% width "
          f"{o['climatology_width90_log10']:.1f} orders of magnitude).", "",
          f"| method | all items | calibration | {es} | needed a second attempt | values repaired |", "|---|---|---|---|---|---|"]
    fb = o["failure_rate_by_split"]
    for m, v in o["failure_rate"].items():
        dg = o["diagnostics"][m]
        L.append(f"| {m} | {v:.1%} | {fb.get('calibration', {}).get(m, float('nan')):.1%} | {fb.get(es, {}).get(m, float('nan')):.1%} | "
                 f"{dg['second_attempt']:.1%} | {dg['repaired']:.1%} |")
    dv = o["diagnostics"].get("vmc", {})
    if "draws_dropped_mean" in dv:
        L += ["", f"VMC simulations: {dv['draws_dropped_mean']:.2%} of draws dropped on average (not finite or not positive); "
                  f"{dv['items_with_over_1pct_dropped']:.1%} of items lost more than 1% of draws; "
                  f"{dv['claims_a_correlation']:.1%} of decompositions stated at least one correlation; "
                  f"correlation matrix repaired in {dv['correlation_matrix_repaired']:.1%}; warnings in {dv['with_warnings']:.1%}."]
    for m in ("dq_ens", "vmc_ens"):
        if "members_ok_mean" in o["diagnostics"].get(m, {}):
            L.append(f"{m}: {o['diagnostics'][m]['members_ok_mean']:.2f} valid members per item on average (of {o['meta']['k']}).")
    L += ["", f"## Scores on the {es} split, all items", "",
          "| method | CRPS mean | CRPS median | cov50 | cov90 | median 90% width | Cooke cal. | fp_score | fallback used |",
          "|---|---|---|---|---|---|---|---|---|"]
    for m, t in o["table"].items():
        if m == "point":
            continue
        L.append(f"| {m} | {t['crps_mean']:.3f} | {t['crps_median']:.3f} | {t['cov50']:.2f} | {t['cov90']:.2f} | "
                 f"{t['width90_log10']:.2f} | {t['cooke_calibration']:.3g} | {t['fp_score']:.3f} | {t['imputed']} |")
    pt = o["table"]["point"]
    L += ["", f"Direct point estimate: fp_score {pt['fp_score']:.3f}, median |log10 error| {pt['median_abs_log10_err']:.3f}.",
          "", "Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. "
              "CRPS is computed from 99 quantiles and reads about 1% high for every method.", "",
          "## Preregistered contrasts (paired bootstrap, 10,000 resamples)", "",
          "| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |",
          "|---|---|---|---|---|---|---|"]
    for c in o["contrasts"]:
        k = c.get("complete_case")
        ccs = f"{k['n']}, {k['mean_diff_a_minus_b']:+.4f}, [{k['ci95'][0]:+.4f}, {k['ci95'][1]:+.4f}]" if k else "n/a"
        holm_s = f"{c['p_holm']:.4f}" if "p_holm" in c else "primary"
        L.append(f"| {c['contrast']} | {c['n']} | {c['mean_diff_a_minus_b']:+.4f} | [{c['ci95'][0]:+.4f}, {c['ci95'][1]:+.4f}] | "
                 f"{c['p_boot']:.4f} | {holm_s} | {ccs} |")
    L += ["", "Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. "
              "Intervals reflect the test items only; the recalibration fit is held fixed.",
          "", "## Recalibration fitted on the calibration split", ""]
    for m, r in o["recalibration"].items():
        flag = f" **at the edge of the search range ({', '.join(r['at_bound'])})**" if r["at_bound"] else ""
        L.append(f"- {m}: shift {r['shift']:+.2f}, scale x{r['scale']:.2f}, CQR90 pad {r['cqr90']:.2f}, CQR50 pad {r['cqr50']:.2f}, "
                 f"fitted on {r['n_fit']} items{flag}")
    L += ["", "## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program", ""]
    for k, v in o["strata_exploratory"].items():
        L.append(f"- {k} (n={v['n']}): {v['crps_diff_vmc_minus_dq_recal']:+.4f} [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]")
    cp = o["contamination_probe"]
    L += ["", "## Contamination probe", "",
          f"Share of direct point estimates within 1.2% of the stated label: {cp['point_within_1.2pct_of_label']:.1%}. "
          f"Among labels with three or more significant digits (n={cp['labels_with_3plus_digits']['n']}), where a chance match is "
          f"unlikely: {cp['labels_with_3plus_digits']['share_matched']:.1%}. Among rounder labels "
          f"(n={cp['labels_with_1_or_2_digits']['n']}): {cp['labels_with_1_or_2_digits']['share_matched']:.1%}. "
          "A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the "
          "direct methods more than VMC.", "",
          "## PIT histograms (10 bins, raw)", ""]
    for m in DIST_METHODS:
        L.append(f"- {m}: {o['table'][m]['pit_hist']}")
    if "served_models" in o["meta"]:
        L += ["", "## Run record", "", f"Served model ids: {o['meta']['served_models']}. Usage: {o['meta'].get('usage')}. "
                                       f"Request settings: `{o['meta'].get('config_key')}`. Code commit `{o['meta'].get('code_commit')}`."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("forecasts")
    ap.add_argument("--report", required=True)
    ap.add_argument("--fermi-dir", required=True, help="raw dataset; answers are read from it by item id")
    ap.add_argument("--frozen", default=None, help="frozen item list used for the run (default: data/frozen_items.json)")
    ap.add_argument("--holdout", default=None)
    ap.add_argument("--split", default="test", choices=["test", "holdout"])
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT / "eval"))
    from run_eval import FROZEN, labels_of, load_items

    meta, rows = load(a.forecasts)
    labels = labels_of(load_items(a.fermi_dir, a.frozen or FROZEN, holdout=a.holdout))
    o = analyze(meta, rows, a.split, labels=labels)
    Path(a.report).write_text(to_markdown(o))
    slim = {k: v for k, v in o.items()}
    Path(a.report).with_suffix(".json").write_text(json.dumps(slim, indent=1, default=float))
    print(to_markdown(o))


if __name__ == "__main__":
    main()
