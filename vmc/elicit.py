"""Turn LLM replies into forecasts. Each function returns a dict with the
forecast (a log10 quantile grid), the raw reply and any failures, so failure
rates per method can be reported rather than silently dropped."""
from __future__ import annotations

import json
import re

import numpy as np

from . import prompts as P
from .backends import Backend
from .engine import simulate
from .model import VMCModel
from .quantiles import QuantileDist, repair_quantiles
from .recalibrate import GRID, grid_from_samples


def extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in reply")
    return json.loads(text[start:end + 1])


def _ask(backend: Backend, prompt: str, temperature: float, sample_index: int, retries: int):
    errors = []
    for attempt in range(retries + 1):
        idx = sample_index * 100 + attempt
        reply = backend.complete(P.SYSTEM, prompt, temperature, idx)
        try:
            return extract_json(reply), reply, errors
        except Exception as e:
            errors.append(f"parse: {e}")
    return None, reply, errors


def direct_point(backend, question, unit, temperature=0.0, sample_index=0, retries=1) -> dict:
    d, reply, errors = _ask(backend, P.direct_point(question, unit), temperature, sample_index, retries)
    try:
        est = float(d["estimate"])
        if est <= 0:
            raise ValueError("non-positive estimate")
        return {"ok": True, "point": est, "grid": None, "errors": errors, "reply": reply}
    except Exception as e:
        return {"ok": False, "errors": errors + [f"invalid: {e}"], "reply": reply}


def quantile_grid(probs, values, lower=0.0, fit_method="metalog") -> tuple[np.ndarray, list[str]]:
    p, v, notes = repair_quantiles(probs, values, lower)
    dist = QuantileDist(p, v, lower=lower, method=fit_method)
    return np.log10(dist.ppf(GRID)), notes + dist.notes


def direct_quantiles(backend, question, unit, temperature=0.0, sample_index=0, retries=1,
                     fit_method="metalog") -> dict:
    d, reply, errors = _ask(backend, P.direct_quantiles(question, unit), temperature, sample_index, retries)
    try:
        q = d["quantiles"]
        probs = [float(k) / 100 for k in q]
        vals = [float(v) for v in q.values()]
        grid, notes = quantile_grid(probs, vals, fit_method=fit_method)
        return {"ok": True, "grid": grid, "point": float(10 ** grid[49]), "repairs": notes,
                "errors": errors, "reply": reply}
    except Exception as e:
        return {"ok": False, "errors": errors + [f"invalid: {e}"], "reply": reply}


def decomposed(backend, question, unit, temperature=0.0, sample_index=0, retries=1,
               n=2**14, seed=0, fit_method="metalog") -> dict:
    """VMC: elicit a decomposition, simulate, return both the copula run and
    the forced-independence run from the same elicitation (so the effect of
    dependence is measured without re-asking the model)."""
    d, reply, errors = _ask(backend, P.decompose(question, unit), temperature, sample_index, retries)
    try:
        model = VMCModel.from_dict(d, question=question, target_unit=unit, fit_method=fit_method)
        res = simulate(model, n=n, seed=seed)
        res_ind = simulate(model, n=n, seed=seed, independent=True)
        if len(res.samples) < n * 0.5:
            raise ValueError(f"{res.n_dropped} of {n} draws non-finite or non-positive")
        grid_self, self_err = None, None
        try:  # the model's own holistic answer from the same reply (control for the MC step)
            aq = d["answer_quantiles"]
            grid_self, _ = quantile_grid([float(k) / 100 for k in aq], [float(x) for x in aq.values()],
                                         fit_method=fit_method)
        except Exception as e:
            self_err = f"answer_quantiles: {type(e).__name__}: {e}"
        return {"ok": True, "grid": grid_from_samples(np.log10(res.samples)),
                "grid_independent": grid_from_samples(np.log10(res_ind.samples)),
                "grid_self": grid_self, "self_error": self_err,
                "point": float(np.median(res.samples)), "model": model.to_dict(),
                "sim": res.summary(), "errors": errors, "reply": reply}
    except Exception as e:
        return {"ok": False, "errors": errors + [f"invalid: {type(e).__name__}: {e}"], "reply": reply}


def pool_grids(grids: list[np.ndarray], how: str = "mixture", n_per: int = 4000, seed: int = 0) -> np.ndarray:
    """Combine k forecasts. 'vincent' averages quantiles (keeps spread of a
    typical member). 'mixture' is the linear opinion pool (adds between-run
    disagreement to the spread). Which helps is an empirical question."""
    G = np.stack(grids)
    if how == "vincent":
        return G.mean(axis=0)
    rng = np.random.default_rng(seed)
    draws = []
    for g in G:
        u = rng.random(n_per)
        draws.append(np.interp(u, GRID, g))
    return grid_from_samples(np.concatenate(draws))
