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
    """Twice the mean pinball loss over the 99 quantile levels of GRID.

    CRPS = 2 * integral_0^1 pinball_p(q_p, y) dp, and this is that integral
    taken as a plain average over p = 0.01 .. 0.99. It is a proper score for
    the 99 quantiles in its own right. As an estimate of the exact CRPS it
    reads high by 0.4% to 1.0% (measured for normal, logistic, metalog and
    simulated-product shapes, truth anywhere from the centre to 6 sd out;
    tests/test_core.py pins this). The excess comes mostly from averaging over
    99 points instead of integrating over the whole unit interval, not from
    the missing outer tails. Because it is a near-constant percentage of each
    score, a forecast three times wider carries three times the absolute
    excess, but the difference between two methods is rescaled by the same 1%
    and cannot change sign."""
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


SCALE_BOUNDS = (0.5, 20.0)   # search range of the affine fit
SHIFT_BOUNDS = (-1.5, 1.5)   # log10 units


def affine_at_bound(shift: float, scale: float) -> list[str]:
    """Which edges of the search grid a fitted (shift, scale) sits on. A fit on
    an edge means the best value may lie outside the range, so the report
    flags it instead of presenting the edge as the optimum."""
    out = []
    if scale <= SCALE_BOUNDS[0] * 1.0001 or scale >= SCALE_BOUNDS[1] * 0.9999:
        out.append("scale")
    if shift <= SHIFT_BOUNDS[0] + 1e-9 or shift >= SHIFT_BOUNDS[1] - 1e-9:
        out.append("shift")
    return out


def crps_from_grids(qgrids: np.ndarray, y: np.ndarray) -> np.ndarray:
    """crps_from_grid for many forecasts at once: rows of `qgrids` against `y`."""
    u = np.asarray(y, float)[:, None] - np.asarray(qgrids, float)
    return 2 * np.maximum(GRID[None, :] * u, (GRID[None, :] - 1) * u).mean(axis=1)


def fit_affine(cal_grids: np.ndarray, cal_y: np.ndarray) -> tuple[float, float]:
    """The (shift, scale) on a fixed 61 x 120 grid with the lowest mean CRPS.

    For a fixed scale the loss is convex in the shift (each forecast quantile
    moves linearly with it and the pinball loss is convex), so the best shift
    is found by bisection on the slope instead of trying all 61. The result is
    the same grid point an exhaustive search returns, about five times faster;
    tests/test_review.py compares the two."""
    scales = np.exp(np.linspace(np.log(SCALE_BOUNDS[0]), np.log(SCALE_BOUNDS[1]), 120))
    shifts = np.linspace(SHIFT_BOUNDS[0], SHIFT_BOUNDS[1], 61)
    G = np.asarray(cal_grids, float)
    y = np.asarray(cal_y, float)[:, None]
    m = G[:, [_idx(0.5)]]
    p = GRID[None, :]
    best = (np.inf, 0.0, 1.0)
    for s in scales:
        resid = y - (m + s * (G - m))  # what is left before the shift

        def loss(j):
            u = resid - shifts[j]
            return 2 * np.maximum(p * u, (p - 1) * u).mean()

        lo, hi = 0, len(shifts) - 1  # leftmost j with loss(j + 1) >= loss(j)
        while lo < hi:
            mid = (lo + hi) // 2
            if loss(mid + 1) >= loss(mid):
                hi = mid
            else:
                lo = mid + 1
        c = loss(lo)
        if c < best[0]:
            best = (c, shifts[lo], s)
    return float(best[1]), float(best[2])
