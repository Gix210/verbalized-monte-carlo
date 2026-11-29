"""Turn LLM replies into forecasts. Each function returns a dict with the
forecast (a log10 quantile grid), the raw reply and any failures, so failure
rates per method can be reported rather than silently dropped.

One rule for every method: a reply is rejected if it has no JSON object or if
it cannot be turned into a valid forecast, and a rejected reply is followed by
one fresh attempt (`retries=1`). Whatever is still invalid after that is
returned with ok=False and counted."""
from __future__ import annotations

import json

import numpy as np
from scipy.stats import norm

from . import prompts as P
from .backends import Backend
from .engine import simulate
from .model import VMCModel
from .quantiles import QuantileDist, parse_quantile_dict, repair_quantiles
from .recalibrate import GRID, grid_from_samples

MIN_VALID_SHARE = 0.5  # a simulation with more than half of its draws invalid is a failed forecast
_MED = int(np.argmin(np.abs(GRID - 0.5)))
_Z = norm.ppf(GRID)


_DECODER = json.JSONDecoder()


def extract_json(text: str) -> dict:
    """The last JSON object in the reply. Models often write some reasoning
    first, and now and then they give an answer, correct themselves and give
    a second one; the last object is the answer they ended on. Text around the
    objects, code fences and braces that are not JSON are skipped. A reply
    that holds exactly one object is read as that object."""
    last, i = None, text.find("{")
    while i != -1:
        try:
            last, end = _DECODER.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
        else:
            i = text.find("{", end)
    if last is None:
        raise ValueError("no JSON object in reply")
    return last


def _elicit(backend: Backend, prompt: str, temperature: float, sample_index: int, retries: int, build) -> dict:
    """Ask up to retries + 1 times. `build` turns the parsed JSON into the
    forecast fields or raises. Attempt a of sample s uses cache index
    s * 100 + a, so every attempt is a distinct, replayable call."""
    errors, reply = [], ""
    for attempt in range(retries + 1):
        reply = backend.complete(P.SYSTEM, prompt, temperature, sample_index * 100 + attempt)
        try:
            d = extract_json(reply)
        except Exception as e:
            errors.append(f"parse: {e}")
            continue
        try:
            out = build(d)
        except Exception as e:
            errors.append(f"invalid: {type(e).__name__}: {e}")
            continue
        out.update(ok=True, errors=errors, reply=reply, attempts=attempt + 1)
        return out
    return {"ok": False, "errors": errors, "reply": reply, "attempts": retries + 1}


def direct_point(backend, question, unit, temperature=0.0, sample_index=0, retries=1) -> dict:
    def build(d):
        raw = d["estimate"]
        est = float(raw)
        if isinstance(raw, bool) or not np.isfinite(est) or est <= 0:
            raise ValueError("estimate must be a finite positive number")
        return {"point": est, "grid": None}

    return _elicit(backend, P.direct_point(question, unit), temperature, sample_index, retries, build)


def quantile_grid(probs, values, lower=0.0, fit_method="metalog") -> tuple[np.ndarray, list[str]]:
    p, v, notes = repair_quantiles(probs, values, lower)
    dist = QuantileDist(p, v, lower=lower, method=fit_method)
    return np.log10(dist.ppf(GRID)), notes + dist.notes


def direct_quantiles(backend, question, unit, temperature=0.0, sample_index=0, retries=1,
                     fit_method="metalog", also_piecewise=False) -> dict:
    """With `also_piecewise`, the same reply is also fitted with piecewise
    (normal-score) tails and returned as `grid_pw`."""
    def build(d):
        probs, vals = parse_quantile_dict(d.get("quantiles"), require_standard=True)
        grid, notes = quantile_grid(probs, vals, fit_method=fit_method)
        out = {"grid": grid, "point": float(10 ** grid[_MED]), "repairs": notes}
        if also_piecewise:
            out["grid_pw"] = quantile_grid(probs, vals, fit_method="piecewise")[0]
        return out

    return _elicit(backend, P.direct_quantiles(question, unit), temperature, sample_index, retries, build)


def decomposed(backend, question, unit, temperature=0.0, sample_index=0, retries=1,
               n=2**14, seed=0, fit_method="metalog", also_piecewise=False) -> dict:
    """VMC: elicit a decomposition and simulate it. One accepted reply yields
    every reading of it, so the comparisons between them never mix replies:
      grid              copula run (the VMC forecast)
      grid_independent  the same inputs forced independent
      grid_self         the model's own quantiles for the answer, no simulation
      grid_pw           (also_piecewise) copula run with piecewise input tails
    A reply is accepted when the VMC forecast itself is valid; a secondary
    reading that cannot be built is None with its reason recorded."""
    def build(d):
        model = VMCModel.from_dict(d, question=question, target_unit=unit, fit_method=fit_method,
                                   require_standard=True)
        res = simulate(model, n=n, seed=seed)
        if len(res.samples) < n * MIN_VALID_SHARE:
            raise ValueError(f"{res.n_dropped} of {n} draws non-finite or non-positive")
        out = {"grid": grid_from_samples(np.log10(res.samples)), "point": float(np.median(res.samples)),
               "model": model.to_dict(), "sim": res.summary(), "drop_share": res.n_dropped / n,
               "repairs": sorted({r for v in model.variables for r in v.repairs}), "warnings": model.warnings}
        res_ind = simulate(model, n=n, seed=seed, independent=True)
        if len(res_ind.samples) < n * MIN_VALID_SHARE:
            out["grid_independent"], out["independent_error"] = None, "more than half of the independent draws invalid"
        else:
            out["grid_independent"], out["independent_error"] = grid_from_samples(np.log10(res_ind.samples)), None
        try:  # the model's own holistic answer from the same reply (control for the Monte Carlo step)
            probs, vals = parse_quantile_dict(d.get("answer_quantiles"), require_standard=True)
            out["grid_self"], out["self_error"] = quantile_grid(probs, vals, fit_method=fit_method)[0], None
        except Exception as e:
            out["grid_self"], out["self_error"] = None, f"answer_quantiles: {type(e).__name__}: {e}"
        if also_piecewise:
            try:
                m_pw = VMCModel.from_dict(d, question=question, target_unit=unit, fit_method="piecewise",
                                          require_standard=True)
                r_pw = simulate(m_pw, n=n, seed=seed)
                if len(r_pw.samples) < n * MIN_VALID_SHARE:
                    raise ValueError(f"{r_pw.n_dropped} of {n} draws non-finite or non-positive")
                out["grid_pw"], out["pw_error"] = grid_from_samples(np.log10(r_pw.samples)), None
            except Exception as e:
                out["grid_pw"], out["pw_error"] = None, f"piecewise: {type(e).__name__}: {e}"
        return out

    return _elicit(backend, P.decompose(question, unit), temperature, sample_index, retries, build)


def _member_cdf(g: np.ndarray, x: np.ndarray) -> np.ndarray:
    """CDF of a forecast stored as a 99-point quantile grid. The normal score
    z = Phi^-1(p) is interpolated linearly against the value and extrapolated
    with the end slopes beyond the 1st and 99th percentiles (the same rule as
    the 'piecewise' fit), so a member's tails are not cut off."""
    g = np.maximum.accumulate(np.asarray(g, float)) + 1e-12 * np.arange(len(g))
    z = np.interp(x, g, _Z)
    z = np.where(x < g[0], _Z[0] + (x - g[0]) * (_Z[1] - _Z[0]) / (g[1] - g[0]), z)
    z = np.where(x > g[-1], _Z[-1] + (x - g[-1]) * (_Z[-1] - _Z[-2]) / (g[-1] - g[-2]), z)
    return norm.cdf(z)


def pool_grids(grids: list[np.ndarray], how: str = "mixture") -> np.ndarray:
    """Combine k forecasts. 'vincent' averages quantiles (keeps the spread of a
    typical member). 'mixture' is the linear opinion pool: the pooled CDF is
    the average of the member CDFs, so disagreement between runs widens it.
    The mixture is computed by inverting that average CDF directly, with no
    sampling noise and no clamping at the members' 1st and 99th percentiles."""
    G = np.stack([np.asarray(g, float) for g in grids])
    if how == "vincent":
        return G.mean(axis=0)
    if how != "mixture":
        raise ValueError(f"unknown pooling rule {how!r}")
    # wide enough for the outer quantiles of the pool: each member out to z = +-6
    lo = min(g[0] - (6 + _Z[0]) * (g[1] - g[0]) / (_Z[1] - _Z[0]) for g in G) - 1e-9
    hi = max(g[-1] + (6 - _Z[-1]) * (g[-1] - g[-2]) / (_Z[-1] - _Z[-2]) for g in G) + 1e-9
    x = np.union1d(np.linspace(lo, hi, 8001), G.ravel())
    cdf = np.mean([_member_cdf(g, x) for g in G], axis=0)
    cdf = np.maximum.accumulate(cdf) + 1e-15 * np.arange(len(x))
    return np.interp(GRID, cdf, x)
