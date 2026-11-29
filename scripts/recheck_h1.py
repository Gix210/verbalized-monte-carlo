"""Recompute the headline result without eval/analyze.py.

    python scripts/recheck_h1.py --fermi-dir ../fermi

A second, deliberately simple implementation of the primary contrast H1: its
own scoring (CRPS as twice the mean pinball loss over 99 quantile levels), its
own brute-force recalibration fit and its own bootstrap. It shares no code
with the analysis script, only the forecast file and the answers. The numbers
differ from the report in the third decimal because the two fits search
different grids; the verdict must be the same.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "scripts"))

P = np.arange(1, 100) / 100.0


def crps(grid, y) -> float:
    d = y - grid
    return float(2 * np.mean(np.where(d >= 0, P * d, (P - 1) * d)))


def affine(grid, shift, scale):
    return grid[49] + shift + scale * (grid - grid[49])


def fit(grids, ys) -> tuple[float, float]:
    """Shift and scale that minimise mean CRPS on the calibration items."""
    best = (np.inf, 0.0, 1.0)
    for scale in np.exp(np.linspace(np.log(0.5), np.log(20), 150)):
        for shift in np.linspace(-1.5, 1.5, 121):
            s = np.mean([crps(affine(g, shift, scale), y) for g, y in zip(grids, ys)])
            if s < best[0]:
                best = (s, shift, scale)
    return best[1], best[2]


def recheck(forecasts_path, fermi_dir, n_boot=10000, seed=12345) -> dict:
    import run_eval as RE

    rows = [json.loads(line) for line in Path(forecasts_path).read_text().splitlines()][1:]
    y = {it["id"]: float(np.log10(it["y"])) for it in RE.load_items(fermi_dir)}
    cal = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    fallback = np.quantile([y[r["id"]] for r in cal], P)  # what a failed forecast is scored with
    out, scores = {"n_calibration": len(cal), "n_test": len(test)}, {}
    for m in ("dq", "vmc"):
        ok = [r for r in cal if r["forecasts"][m]["ok"]]
        shift, scale = fit([np.array(r["forecasts"][m]["grid"]) for r in ok], [y[r["id"]] for r in ok])
        raw, rec, valid, inside = [], [], [], []
        for r in test:
            f = r["forecasts"][m]
            g = np.array(f["grid"]) if f["ok"] else fallback
            raw.append(crps(g, y[r["id"]]))
            rec.append(crps(affine(g, shift, scale), y[r["id"]]) if f["ok"] else raw[-1])
            valid.append(bool(f["ok"]))
            inside.append(bool(g[4] <= y[r["id"]] <= g[94]))
        scores[m] = (np.array(rec), np.array(valid))
        out[m] = {"fit_items": len(ok), "shift": round(float(shift), 3), "scale": round(float(scale), 3),
                  "test_failures": int(len(test) - sum(valid)), "crps_raw": round(float(np.mean(raw)), 4),
                  "crps_recalibrated": round(float(np.mean(rec)), 4), "coverage90_raw": round(float(np.mean(inside)), 3)}
    d = scores["vmc"][0] - scores["dq"][0]
    both = scores["vmc"][1] & scores["dq"][1]
    rng = np.random.default_rng(seed)
    boot = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n_boot)])
    lo, hi = np.quantile(boot, [0.025, 0.975])
    out["h1_all_items"] = {"mean_diff": round(float(d.mean()), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)],
                           "verdict": "VMC better" if hi < 0 else "VMC worse" if lo > 0 else "no difference detected"}
    out["h1_both_answered"] = {"n": int(both.sum()), "mean_diff": round(float(d[both].mean()), 4)}
    out["items_vmc_better"], out["items_direct_better"] = int((d < 0).sum()), int((d > 0).sum())
    out["share_of_gap_from_items_with_a_failure"] = round(float(d[~both].sum() / d.sum()), 2)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fermi-dir", required=True)
    ap.add_argument("--forecasts", default=str(ROOT / "results/forecasts_sonnet.jsonl"))
    a = ap.parse_args()
    print(json.dumps(recheck(a.forecasts, a.fermi_dir), indent=1))
