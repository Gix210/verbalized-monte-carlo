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


def repair_quantiles(probs, values, lower=None):
    """Best-effort repair of a malformed elicitation. Returns (probs, values, notes).

    Sorting is allowed (the model sometimes lists values out of order); ties
    are broken by a 1e-6 relative nudge; values at/below the lower bound are
    raised just above it. Every repair is reported so it can be counted.
    """
    notes = []
    p = np.asarray(probs, float)
    v = np.asarray(values, float)
    o = np.argsort(p)
    p, v = p[o], v[o]
    if np.any(np.diff(v) < 0):
        v = np.sort(v)
        notes.append("values sorted")
    if lower is not None and np.any(v <= lower):
        floor = lower + max(abs(lower), 1.0) * 1e-9
        v = np.maximum(v, floor)
        notes.append("values raised above lower bound")
    for i in range(1, len(v)):
        if v[i] <= v[i - 1]:
            v[i] = v[i - 1] + max(abs(v[i - 1]), 1e-12) * 1e-6
            if "ties broken" not in notes:
                notes.append("ties broken")
    return p, v, notes
