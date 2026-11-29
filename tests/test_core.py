"""Checks against answers known independently of any LLM: closed forms,
analytic distributions and synthetic ground truth."""
import json

import numpy as np
import pytest
from scipy.stats import lognorm, norm, spearmanr

from vmc import formula as F
from vmc.backends import CachedBackend, CacheMiss, ScriptedBackend
from vmc.elicit import decomposed, direct_quantiles, extract_json, pool_grids
from vmc.engine import sensitivity, simulate
from vmc.model import VMCModel
from vmc.quantiles import ElicitationError, QuantileDist
from vmc.recalibrate import GRID, apply_affine, apply_cqr, crps_from_grid, fit_affine, fit_cqr
from vmc.sampling import correlate, uniforms
from vmc.scoring import cooke_calibration, crps_normal, crps_samples, fp_score, pinball

P5 = np.array([0.05, 0.25, 0.5, 0.75, 0.95])


def lognormal_q(median, sigma_log):
    return {str(int(p * 100)): float(median * np.exp(sigma_log * norm.ppf(p))) for p in P5}


# ---------- quantile distributions ----------

def test_metalog_matches_normal_inside_elicited_range():
    d = QuantileDist(P5, 10 + 2 * norm.ppf(P5), lower=None)
    assert d.method == "metalog"
    u = np.linspace(0.05, 0.95, 37)
    assert np.allclose(d.ppf(u), 10 + 2 * norm.ppf(u), atol=0.02)


def test_metalog_tails_beyond_5_95_are_heavier_than_normal():
    # Tail shape beyond the outer elicited quantiles is an assumption, not data.
    # Metalog extrapolates with logistic-like tails; piecewise uses normal tails.
    # The eval runs both (see PREREGISTRATION.md, S2).
    d = QuantileDist(P5, norm.ppf(P5), lower=None)
    assert d.ppf(0.001) < norm.ppf(0.001) and d.ppf(0.999) > norm.ppf(0.999)


def test_piecewise_is_exact_for_lognormal():
    true = lognorm(s=0.8, scale=50)
    d = QuantileDist(P5, true.ppf(P5), lower=0.0, method="piecewise")
    u = np.array([0.001, 0.01, 0.1, 0.5, 0.9, 0.99, 0.999])
    assert np.allclose(d.ppf(u) / true.ppf(u), 1, rtol=1e-6)


def test_piecewise_monotone_and_respects_bound():
    d = QuantileDist(P5, [1, 2, 3, 50, 51], lower=0.0, method="piecewise")
    x = d.ppf(np.linspace(1e-6, 1 - 1e-6, 5000))
    assert np.all(np.diff(x) >= 0) and x.min() > 0


def test_infeasible_metalog_falls_back():
    d = QuantileDist(P5, [1, 2, 3, 50, 51], lower=None)
    assert d.method == "piecewise" and d.notes


@pytest.mark.parametrize("vals", [[1, 1, 2, 3, 4], [5, 4, 3, 2, 1], [0, 1, 2, 3, 4]])
def test_bad_elicitations_rejected(vals):
    with pytest.raises(ElicitationError):
        QuantileDist(P5, vals, lower=0.0)


# ---------- formula safety ----------

@pytest.mark.parametrize("bad", ["__import__('os').system('ls')", "a.real", "[a for a in b]",
                                 "lambda: 1", "a[0]", "open('x')", "c + 1"])
def test_formula_rejects(bad):
    with pytest.raises(F.FormulaError):
        F.parse(bad, {"a", "b"})


def test_formula_vectorized():
    t = F.parse("a * b ^ 2 / max(a, 1) + log(b)", {"a", "b"})
    a, b = np.array([1.0, 2.0]), np.array([3.0, 4.0])
    assert np.allclose(F.evaluate(t, {"a": a, "b": b}), a * b**2 / np.maximum(a, 1) + np.log(b))


# ---------- sampling ----------

def test_copula_hits_target_spearman():
    S = np.array([[1, 0.6, -0.3], [0.6, 1, 0.0], [-0.3, 0.0, 1]])
    u, rep = correlate(uniforms(2**15, 3, "sobol", 1), S)
    got = spearmanr(u).statistic
    assert not rep and np.allclose(got, S, atol=0.02)
    assert np.allclose(u.mean(0), 0.5, atol=0.01)  # margins stay uniform


def test_impossible_correlations_repaired():
    S = np.array([[1, 0.9, 0.9], [0.9, 1, -0.9], [0.9, -0.9, 1]])
    _, rep = correlate(uniforms(1024, 3, "mc", 0), S)
    assert rep


def test_sobol_beats_mc_on_smooth_integral():
    f = lambda u: np.exp(u.sum(1))  # E = (e-1)^3
    truth = (np.e - 1) ** 3
    err = {m: np.mean([abs(f(uniforms(4096, 3, m, s)).mean() - truth) for s in range(20)]) for m in ("mc", "sobol")}
    assert err["sobol"] < err["mc"] / 5


# ---------- engine against analytic results ----------

def _model(vars_, formula, corr=()):
    return VMCModel.from_dict({"formula": formula, "correlations": list(corr), "variables": [
        {"name": n, "lower_bound": 0, "quantiles": q} for n, q in vars_]})


def test_product_of_lognormals_matches_closed_form():
    # log X ~ N(log 100, 0.5^2), log Y ~ N(log 20, 0.3^2) independent
    m = _model([("x", lognormal_q(100, 0.5)), ("y", lognormal_q(20, 0.3))], "x * y")
    res = simulate(m, n=2**15)
    s = np.sqrt(0.5**2 + 0.3**2)
    for p in (0.05, 0.5, 0.95):
        assert res.quantile(p) == pytest.approx(2000 * np.exp(s * norm.ppf(p)), rel=0.02)


def test_correlation_widens_product_as_theory_says():
    rho_s = 0.7
    m = _model([("x", lognormal_q(1, 0.5)), ("y", lognormal_q(1, 0.5))], "x * y",
               [{"a": "x", "b": "y", "spearman": rho_s}])
    r = 2 * np.sin(np.pi * rho_s / 6)
    sd = np.log(simulate(m, n=2**15).samples).std()
    assert sd == pytest.approx(np.sqrt(0.25 + 0.25 + 2 * r * 0.25), rel=0.02)
    sd_ind = np.log(simulate(m, n=2**15, independent=True).samples).std()
    assert sd_ind == pytest.approx(np.sqrt(0.5), rel=0.02)


def test_mc_standard_error_is_honest():
    m = _model([("x", lognormal_q(100, 0.5))], "x")
    res = simulate(m, n=2**12, method="mc", seed=3, replicates=16)
    # median of log10 over many replicate runs scatters about by the reported s.e. * sqrt(R)
    assert 0 < res.median_se_log10 < 0.01


def test_sensitivity_ranks_dominant_input_first():
    m = _model([("big", lognormal_q(1, 1.0)), ("small", lognormal_q(1, 0.1))], "big * small")
    s = sensitivity(simulate(m))
    assert list(s)[0] == "big" and s["big"]["share"] > 0.9


# ---------- scoring ----------

def test_crps_samples_matches_closed_form():
    rng = np.random.default_rng(0)
    x = rng.normal(1.0, 2.0, 200_000)
    for y in (-3, 0.5, 4):
        assert crps_samples(x, y) == pytest.approx(crps_normal(1, 2, y), rel=0.01)


def test_crps_grid_close_to_closed_form():
    g = 1.0 + 2.0 * norm.ppf(GRID)
    assert crps_from_grid(g, 0.5) == pytest.approx(crps_normal(1, 2, 0.5), rel=0.05)


def test_crps_is_proper_on_average():
    # truth ~ N(0,1); forecasting N(0,1) beats N(0,0.5) and N(0,2) on average
    rng = np.random.default_rng(1)
    ys = rng.normal(0, 1, 4000)
    score = {s: np.mean([crps_normal(0, s, y) for y in ys]) for s in (0.5, 1.0, 2.0)}
    assert score[1.0] < score[0.5] and score[1.0] < score[2.0]


def test_pinball_zero_at_truth():
    assert pinball({0.5: 3.0}, 3.0) == 0


def test_fp_score_matches_paper_definition():
    assert fp_score(100, 100) == 1 and fp_score(1000, 100) == pytest.approx(2 / 3) and fp_score(1e5, 1) == 0


def test_cooke_separates_calibrated_from_overconfident():
    rng = np.random.default_rng(2)
    y = rng.normal(0, 1, 200)
    z = norm.ppf([0.05, 0.5, 0.95])
    good = cooke_calibration(*(np.full(200, q) for q in z), y)["score"]
    over = cooke_calibration(*(np.full(200, q * 0.4) for q in z), y)["score"]
    assert good > 0.05 and over < 1e-6


# ---------- recalibration ----------

def test_cqr_restores_coverage_for_overconfident_forecaster():
    rng = np.random.default_rng(3)
    mu = rng.normal(0, 3, 600)
    y = mu + rng.normal(0, 1, 600)
    grids = np.stack([m + 0.3 * norm.ppf(GRID) for m in mu])  # sd 0.3 vs true 1
    qhat = fit_cqr(grids[:300], y[:300], 0.9)
    cov = np.mean([lo <= t <= hi for g, t in zip(grids[300:], y[300:]) for lo, hi in [apply_cqr(g, 0.9, qhat)]])
    assert 0.85 < cov < 0.95


def test_affine_recovers_true_scale():
    rng = np.random.default_rng(4)
    mu = rng.normal(0, 3, 400)
    y = mu + 0.2 + rng.normal(0, 1, 400)
    grids = np.stack([m + 0.25 * norm.ppf(GRID) for m in mu])
    b, s = fit_affine(grids, y)
    assert s == pytest.approx(4.0, rel=0.15) and b == pytest.approx(0.2, abs=0.15)
    assert np.mean([crps_from_grid(apply_affine(g, b, s), t) for g, t in zip(grids, y)]) < \
        np.mean([crps_from_grid(g, t) for g, t in zip(grids, y)])


def test_mixture_pool_wider_than_vincent():
    g1, g2 = norm.ppf(GRID), 2 + norm.ppf(GRID)
    v, m = pool_grids([g1, g2], "vincent"), pool_grids([g1, g2], "mixture")
    assert (m[94] - m[4]) > (v[94] - v[4])


# ---------- elicitation plumbing, end to end with a scripted LLM ----------

DECOMP = {"variables": [{"name": "a", "unit": "", "lower_bound": 0, "quantiles": lognormal_q(10, 0.4)},
                        {"name": "b", "unit": "", "lower_bound": 0, "quantiles": lognormal_q(5, 0.4)}],
          "formula": "a * b", "correlations": [{"a": "a", "b": "b", "spearman": 0.5}],
          "answer_quantiles": lognormal_q(48, 0.2)}


def _scripted(prompt, idx):
    if "decomposition" in prompt:
        return "```json\n" + json.dumps(DECOMP) + "\n```"
    if "quantiles" in prompt:
        return json.dumps({"quantiles": lognormal_q(50, 0.3)})
    return json.dumps({"estimate": 50})


def test_end_to_end_and_replay(tmp_path):
    cache = tmp_path / "c.jsonl"
    live = CachedBackend(ScriptedBackend(_scripted), cache)
    out = decomposed(live, "q?", "")
    d = direct_quantiles(live, "q?", "")
    assert out["ok"] and d["ok"]
    assert 10 ** out["grid"][49] == pytest.approx(50, rel=0.03)
    assert 10 ** out["grid_self"][49] == pytest.approx(48, rel=0.01)  # the model's own answer is kept separately
    # copula run is wider than the independent run from the same elicitation
    w = lambda g: g[94] - g[4]
    assert w(out["grid"]) > w(out["grid_independent"])
    replay = CachedBackend(None, cache, name=live.name)
    assert np.allclose(decomposed(replay, "q?", "")["grid"], out["grid"])
    with pytest.raises(CacheMiss):
        replay.complete("s", "never asked", 0.0)


def test_parse_failures_are_reported_not_hidden():
    be = ScriptedBackend(lambda p, i: "sorry, no json")
    out = decomposed(be, "q?", "", retries=1)
    assert not out["ok"] and len(out["errors"]) >= 2


def test_extract_json_tolerates_prose():
    assert extract_json('Sure! {"estimate": 3} hope that helps')["estimate"] == 3
