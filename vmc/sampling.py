"""Uniform point sets and the Gaussian copula.

All randomness flows through `uniforms`, so swapping plain Monte Carlo for
Latin hypercube or scrambled Sobol is one argument. Dependence is imposed by
mapping uniforms through a Gaussian copula built from Spearman rank
correlations (the quantity people and LLMs can state with some meaning).
"""
from __future__ import annotations

import numpy as np
from scipy.stats import norm, qmc


def uniforms(n: int, d: int, method: str = "sobol", seed: int | None = 0) -> np.ndarray:
    if method == "mc":
        return np.random.default_rng(seed).random((n, d))
    if method == "lhs":
        return qmc.LatinHypercube(d=d, seed=seed).random(n)
    if method == "sobol":
        m = int(np.ceil(np.log2(max(n, 2))))
        return qmc.Sobol(d=d, scramble=True, seed=seed).random_base2(m)[:n]
    raise ValueError(f"unknown method {method}")


def spearman_to_pearson(rho_s: np.ndarray) -> np.ndarray:
    """For a Gaussian copula, Pearson r of the latent normals that yields a
    target Spearman rho is 2 sin(pi rho / 6)."""
    return 2.0 * np.sin(np.pi * np.asarray(rho_s) / 6.0)


def nearest_correlation(c: np.ndarray, floor: float = 1e-8) -> tuple[np.ndarray, bool]:
    """Clip negative eigenvalues and rescale to unit diagonal.

    Elicited pairwise correlations are often jointly impossible. Returns the
    repaired matrix and whether a repair was needed. This is the simple
    eigenvalue-clipping method, not Higham's alternating projections; it is
    adequate for the small matrices here and is reported when used."""
    c = (c + c.T) / 2.0
    w, v = np.linalg.eigh(c)
    if w.min() >= floor:
        return c, False
    w = np.clip(w, floor, None)
    c2 = v @ np.diag(w) @ v.T
    d = np.sqrt(np.diag(c2))
    c2 = c2 / np.outer(d, d)
    np.fill_diagonal(c2, 1.0)
    return c2, True


def correlate(u: np.ndarray, spearman: np.ndarray) -> tuple[np.ndarray, bool]:
    """Map independent uniforms (n, d) to dependent uniforms with the given
    Spearman rank-correlation matrix via a Gaussian copula."""
    r = spearman_to_pearson(spearman)
    np.fill_diagonal(r, 1.0)
    r, repaired = nearest_correlation(r)
    L = np.linalg.cholesky(r)
    z = norm.ppf(np.clip(u, 1e-12, 1 - 1e-12)) @ L.T
    return norm.cdf(z), repaired
