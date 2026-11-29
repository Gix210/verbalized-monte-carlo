"""Post-hoc recalibration, fitted only on the calibration split.

Every forecast is stored as a grid of log10 quantiles at levels GRID. Two
recalibrations are provided:

- conformalized quantile regression (Romano, Patterson & Candes 2019) for a
  central interval. Finite-sample marginal coverage guarantee, assuming
  calibration and test items are exchangeable.
- affine: t -> median + shift + scale * (t - median) on the log10 grid, with
  (shift, scale) chosen to minimize mean CRPS on the calibration split. No
  coverage guarantee; it repairs the whole distribution, which is what CRPS
  sees. Two parameters, so overfitting risk on ~100+ items is small.
"""
from __future__ import annotations

import numpy as np

GRID = np.round(np.arange(1, 100) / 100.0, 2)  # 0.01 .. 0.99


def grid_from_samples(log10_samples: np.ndarray) -> np.ndarray:
    return np.quantile(log10_samples, GRID)


def crps_from_grid(qgrid: np.ndarray, y: float) -> float:
    """CRPS = 2 * integral_0^1 pinball_p(q_p, y) dp, approximated on GRID
    (midpoint rule; the 1% tails are ignored, a small, method-neutral bias)."""
    p = GRID
    loss = np.maximum(p * (y - qgrid), (p - 1) * (y - qgrid))
    return float(2 * loss.mean())


def _idx(p: float) -> int:
    return int(np.argmin(np.abs(GRID - p)))


def interval(qgrid: np.ndarray, level: float) -> tuple[float, float]:
    a = (1 - level) / 2
    return float(qgrid[_idx(a)]), float(qgrid[_idx(1 - a)])


def fit_cqr(cal_grids: np.ndarray, cal_y: np.ndarray, level: float) -> float:
    a = (1 - level) / 2
    lo, hi = cal_grids[:, _idx(a)], cal_grids[:, _idx(1 - a)]
    scores = np.maximum(lo - cal_y, cal_y - hi)
    n = len(scores)
    k = int(np.ceil((n + 1) * level))
    if k > n:
        return float("inf")
    return float(np.sort(scores)[k - 1])


def apply_cqr(qgrid: np.ndarray, level: float, qhat: float) -> tuple[float, float]:
    lo, hi = interval(qgrid, level)
    return lo - qhat, hi + qhat


def apply_affine(qgrid: np.ndarray, shift: float, scale: float) -> np.ndarray:
    m = qgrid[_idx(0.5)]
    return m + shift + scale * (qgrid - m)


def fit_affine(cal_grids: np.ndarray, cal_y: np.ndarray) -> tuple[float, float]:
    scales = np.exp(np.linspace(np.log(0.5), np.log(20), 120))
    shifts = np.linspace(-1.5, 1.5, 61)
    G = np.asarray(cal_grids, float)
    y = np.asarray(cal_y, float)[:, None]
    m = G[:, [_idx(0.5)]]
    p = GRID[None, :]
    best = (np.inf, 0.0, 1.0)
    for s in scales:
        base = m + s * (G - m)
        for b in shifts:
            q = base + b
            c = 2 * np.maximum(p * (y - q), (p - 1) * (y - q)).mean()
            if c < best[0]:
                best = (c, b, s)
    return float(best[1]), float(best[2])
