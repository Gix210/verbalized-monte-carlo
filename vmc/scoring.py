"""Proper scoring rules and calibration diagnostics.

Fermi answers span many orders of magnitude, so everything is scored on
log10 of the quantity. A CRPS of 0.5 then means "on average about half an
order of magnitude off, with credit for honest spread".
"""
from __future__ import annotations

import numpy as np
from scipy.stats import chi2


def crps_samples(samples: np.ndarray, y: float) -> float:
    """CRPS of an empirical distribution: E|X - y| - 0.5 E|X - X'|.
    Uses the sorted-sample identity, O(n log n)."""
    x = np.sort(np.asarray(samples, float))
    n = len(x)
    term1 = np.mean(np.abs(x - y))
    i = np.arange(1, n + 1)
    term2 = np.sum((2 * i - n - 1) * x) / (n * n)  # = 0.5 * E|X - X'|
    return float(term1 - term2)


def crps_normal(mu: float, sigma: float, y: float) -> float:
    """Closed-form CRPS of N(mu, sigma^2); used to test crps_samples."""
    from scipy.stats import norm

    z = (y - mu) / sigma
    return float(sigma * (z * (2 * norm.cdf(z) - 1) + 2 * norm.pdf(z) - 1 / np.sqrt(np.pi)))


def pinball(q: dict[float, float], y: float) -> float:
    """Mean quantile (pinball) loss over the given quantile levels."""
    losses = [max(p * (y - v), (p - 1) * (y - v)) for p, v in q.items()]
    return float(np.mean(losses))


def pit(samples: np.ndarray, y: float) -> float:
    return float(np.mean(np.asarray(samples) <= y))


def interval_score(lo: float, hi: float, y: float, alpha: float) -> float:
    """Winkler / Gneiting-Raftery interval score for a central (1 - alpha) interval."""
    return float((hi - lo) + (2 / alpha) * max(lo - y, 0) + (2 / alpha) * max(y - hi, 0))


def fp_score(pred: float, true: float) -> float:
    """The Fermi Problems paper metric: max(0, 3 - |log10(pred/true)|) / 3."""
    if pred <= 0 or true <= 0:
        return 0.0
    return max(0.0, 3 - abs(np.log10(pred / true))) / 3


def cooke_calibration(q05: np.ndarray, q50: np.ndarray, q95: np.ndarray, y: np.ndarray) -> dict:
    """Cooke's Classical Model statistical-accuracy score for 5/50/95 quantiles.

    Realizations fall into 4 inter-quantile bins with expected probabilities
    p = (0.05, 0.45, 0.45, 0.05). With empirical bin frequencies s over N
    items, 2 N KL(s || p) is asymptotically chi-square with 3 dof; the score
    is the p-value. High is good. A perfectly calibrated forecaster scores
    roughly uniform on [0, 1] across studies; overconfidence drives it to 0.
    Note: the test assumes independent items (see Hanea & Nane 2021)."""
    q05, q50, q95, y = map(np.asarray, (q05, q50, q95, y))
    bins = np.select([y < q05, y < q50, y <= q95], [0, 1, 2], default=3)
    N = len(y)
    s = np.bincount(bins, minlength=4) / N
    p = np.array([0.05, 0.45, 0.45, 0.05])
    with np.errstate(divide="ignore", invalid="ignore"):
        kl = np.nansum(np.where(s > 0, s * np.log(s / p), 0.0))
    stat = 2 * N * kl
    return {"score": float(chi2.sf(stat, df=3)), "bin_freq": s.tolist(), "N": int(N), "stat": float(stat)}


def pit_histogram(pits: np.ndarray, bins: int = 10) -> list[int]:
    return np.histogram(pits, bins=bins, range=(0, 1))[0].tolist()
