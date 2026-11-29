"""Run the Monte Carlo and summarize the output distribution."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.stats import spearmanr

from . import formula as F
from .model import VMCModel
from .sampling import correlate, uniforms


@dataclass
class SimResult:
    samples: np.ndarray            # output draws, non-finite removed
    inputs: dict[str, np.ndarray]  # input draws aligned with samples
    n_requested: int
    n_dropped: int                 # non-finite or non-positive outputs
    method: str
    dependence: str
    correlation_repaired: bool
    replicate_medians: np.ndarray = field(default_factory=lambda: np.array([]))

    def quantile(self, p):
        return np.quantile(self.samples, p)

    @property
    def median_se_log10(self) -> float:
        """Monte Carlo standard error of log10(median), from independent
        randomized replicates. This is the simulation noise only; it says
        nothing about whether the elicited inputs are right."""
        r = self.replicate_medians
        if len(r) < 2:
            return float("nan")
        lr = np.log10(r[r > 0])
        return float(lr.std(ddof=1) / np.sqrt(len(lr)))

    def summary(self, probs=(0.05, 0.25, 0.5, 0.75, 0.95)) -> dict:
        return {"quantiles": {str(p): float(self.quantile(p)) for p in probs},
                "n": int(len(self.samples)), "dropped": self.n_dropped,
                "median_se_log10": self.median_se_log10, "method": self.method,
                "dependence": self.dependence, "correlation_repaired": self.correlation_repaired}


def _one_run(model: VMCModel, n: int, method: str, seed: int, independent: bool):
    d = len(model.variables)
    u = uniforms(n, d, method=method, seed=seed)
    repaired = False
    if not independent and d > 1 and not np.allclose(model.spearman, np.eye(d)):
        u, repaired = correlate(u, model.spearman)
    env = {v.name: v.dist.ppf(u[:, i]) for i, v in enumerate(model.variables)}
    out = F.evaluate(model.tree, env)
    out = np.broadcast_to(out, (n,)).astype(float)
    ok = np.isfinite(out) & (out > 0)
    return out[ok], {k: np.broadcast_to(x, (n,))[ok] for k, x in env.items()}, int((~ok).sum()), repaired


def simulate(model: VMCModel, n: int = 2**14, method: str = "sobol", seed: int = 0,
             independent: bool = False, replicates: int = 8) -> SimResult:
    """Main run plus `replicates` independently scrambled/seeded runs of size
    n // replicates, used only to estimate Monte Carlo error.

    Outputs that are not finite and positive are dropped and counted; the
    estimation targets here are positive quantities. A high drop count means
    the formula or the inputs are broken, and it is surfaced, not hidden."""
    samples, inputs, dropped, repaired = _one_run(model, n, method, seed, independent)
    meds = []
    m = max(n // replicates, 256)
    for r in range(replicates):
        s, _, _, _ = _one_run(model, m, method, seed + 1000 + r, independent)
        if len(s):
            meds.append(np.median(s))
    return SimResult(samples, inputs, n, dropped, method,
                     "independent" if independent else "gaussian_copula", repaired, np.array(meds))


def sensitivity(res: SimResult) -> dict[str, dict]:
    """Rank-correlation sensitivity of log output to each input, plus the
    normalized squared rank correlation as a rough share of output variance.
    With correlated inputs these shares overlap and should be read as
    rankings, not as a variance decomposition."""
    y = np.log(res.samples)
    rows = {}
    for k, x in res.inputs.items():
        rho = spearmanr(x, y).statistic if np.ptp(x) > 0 else 0.0
        rows[k] = {"spearman": float(rho)}
    tot = sum(r["spearman"] ** 2 for r in rows.values()) or 1.0
    for r in rows.values():
        r["share"] = r["spearman"] ** 2 / tot
    return dict(sorted(rows.items(), key=lambda kv: -kv[1]["share"]))
