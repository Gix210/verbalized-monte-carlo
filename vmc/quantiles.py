"""Distributions defined by a handful of elicited quantiles.

An elicited distribution is a set of (probability, value) pairs, usually at
5/25/50/75/95. We turn it into a full quantile function so it can be sampled
by inverse transform (which is what makes copulas and QMC work).

Two fits are available:
- metalog (Keelin 2016): smooth, flexible, exact through up to 5 points.
  Fitted in log space when the quantity has a lower bound, so the result
  respects the bound. Metalogs can be infeasible (non-monotone); we check.
- piecewise: monotone interpolation of value against the normal score
  z = Phi^-1(p), with linear extrapolation in z beyond the outer points.
  Always feasible. Used as the fallback, and the choice is recorded.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.stats import norm

_EPS = 1e-12
STANDARD_PROBS = (0.05, 0.25, 0.5, 0.75, 0.95)


class ElicitationError(ValueError):
    pass


def _metalog_basis(y: np.ndarray, k: int) -> np.ndarray:
    y = np.asarray(y, dtype=float)
    L = np.log(y / (1.0 - y))
    c = y - 0.5
    cols = [np.ones_like(y), L, c * L, c, c**2][:k]
    return np.stack(cols, axis=-1)


@dataclass
class QuantileDist:
    probs: np.ndarray
    values: np.ndarray
    lower: float | None = None  # hard lower bound (e.g. 0 for counts)
    method: str = "metalog"
    notes: list[str] = field(default_factory=list)

    def __post_init__(self):
        p = np.asarray(self.probs, dtype=float)
        v = np.asarray(self.values, dtype=float)
        if p.shape != v.shape or p.ndim != 1 or len(p) < 2:
            raise ElicitationError("need at least two (prob, value) pairs of equal length")
        order = np.argsort(p)
        p, v = p[order], v[order]
        if np.any((p <= 0) | (p >= 1)):
            raise ElicitationError("probabilities must be strictly inside (0, 1)")
        if not np.all(np.isfinite(v)):
            raise ElicitationError("non-finite elicited value")
        if self.lower is not None and np.any(v <= self.lower):
            raise ElicitationError(f"elicited value at or below lower bound {self.lower}")
        if np.any(np.diff(v) <= 0):
            raise ElicitationError("elicited quantiles must be strictly increasing")
        self.probs, self.values = p, v
        self._x = self._transform(v)
        self._fit()

    # transform to an unbounded space
    def _transform(self, x):
        return np.log(np.asarray(x) - self.lower) if self.lower is not None else np.asarray(x, float)

    def _untransform(self, t):
        return np.exp(t) + self.lower if self.lower is not None else t

    def _fit(self):
        if self.method == "metalog":
            k = min(len(self.probs), 5)
            Y = _metalog_basis(self.probs, k)
            a, *_ = np.linalg.lstsq(Y, self._x, rcond=None)
            self._a, self._k = a, k
            if not self._metalog_feasible():
                self.notes.append("metalog infeasible (non-monotone); fell back to piecewise")
                self.method = "piecewise"
        if self.method == "piecewise":
            self._z = norm.ppf(self.probs)
        elif self.method != "metalog":
            raise ValueError(f"unknown method {self.method}")

    def _metalog_feasible(self) -> bool:
        y = np.unique(np.concatenate([np.linspace(1e-6, 1e-3, 200), np.linspace(1e-3, 1 - 1e-3, 4000),
                                      np.linspace(1 - 1e-3, 1 - 1e-6, 200)]))
        t = _metalog_basis(y, self._k) @ self._a
        return bool(np.all(np.diff(t) > 0))

    def ppf_transformed(self, u):
        u = np.clip(np.asarray(u, dtype=float), _EPS, 1 - _EPS)
        if self.method == "metalog":
            return _metalog_basis(u, self._k) @ self._a
        z = norm.ppf(u)
        zs, xs = self._z, self._x
        out = np.interp(z, zs, xs)
        lo_slope = (xs[1] - xs[0]) / (zs[1] - zs[0])
        hi_slope = (xs[-1] - xs[-2]) / (zs[-1] - zs[-2])
        out = np.where(z < zs[0], xs[0] + (z - zs[0]) * lo_slope, out)
        out = np.where(z > zs[-1], xs[-1] + (z - zs[-1]) * hi_slope, out)
        return out

    def ppf(self, u):
        return self._untransform(self.ppf_transformed(u))

    def sample(self, n: int, rng: np.random.Generator | None = None):
        rng = rng or np.random.default_rng()
        return self.ppf(rng.random(n))

    def to_dict(self) -> dict:
        return {"probs": self.probs.tolist(), "values": self.values.tolist(), "lower": self.lower,
                "method": self.method, "notes": self.notes}


def parse_quantile_dict(q, require_standard: bool = False):
    """Turn {"5": v, "25": v, ...} into (probs, values).

    Keys may be percentages ("5") or fractions ("0.05"); every path through the
    code uses this one rule. With `require_standard` the reply must contain
    exactly the 5/25/50/75/95 quantiles that the prompts ask for, so a reply
    with other or fewer levels is counted as invalid instead of being fitted
    quietly to something the model did not say."""
    if not isinstance(q, dict) or not q:
        raise ElicitationError("quantiles must be a non-empty JSON object")
    probs, vals = [], []
    for k, v in q.items():
        if isinstance(v, bool):
            raise ElicitationError(f"non-numeric quantile value for {k!r}")
        try:
            f, x = float(k), float(v)
        except (TypeError, ValueError):
            raise ElicitationError(f"non-numeric quantile entry {k!r}: {v!r}") from None
        probs.append(f / 100.0 if f >= 1 else f)
        vals.append(x)
    probs, vals = np.array(probs), np.array(vals)
    if len(np.unique(np.round(probs, 9))) != len(probs):
        raise ElicitationError("duplicate quantile levels")
    if require_standard and sorted(np.round(probs, 6).tolist()) != list(STANDARD_PROBS):
        raise ElicitationError(f"expected exactly the 5/25/50/75/95 quantiles, got levels {sorted(probs.tolist())}")
    return probs, vals


def repair_quantiles(probs, values, lower=None):
    """Best-effort repair of a malformed elicitation. Returns (probs, values, notes).

    Sorting is allowed (the model sometimes lists values out of order) and ties
    are broken by a 1e-6 relative nudge. Every repair is reported so it can be
    counted.

    A value at or below the lower bound is NOT repaired. Raising a 5th
    percentile of 0 to 1e-9 used to pass as a repair, but in log space that
    invents a tail nine orders of magnitude long. Such a reply contradicts its
    own bound, so QuantileDist rejects it and it is counted as invalid.
    """
    notes = []
    p = np.asarray(probs, float)
    v = np.asarray(values, float)
    o = np.argsort(p)
    p, v = p[o], v[o]
    if np.any(np.diff(v) < 0):
        v = np.sort(v)
        notes.append("values sorted")
    for i in range(1, len(v)):
        if v[i] <= v[i - 1]:
            v[i] = v[i - 1] + max(abs(v[i - 1]), 1e-12) * 1e-6
            if "ties broken" not in notes:
                notes.append("ties broken")
    return p, v, notes
