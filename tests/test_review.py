"""Tests added by the independent review (2026-11-29).

Each one pins a behaviour to a value worked out by hand or by an independent
formula, so that a wrong implementation fails. Most of them correspond to a
deliberate bug that the original 37 tests did not notice."""
import json
import threading
import time

import numpy as np
import pytest
from scipy.optimize import brentq
from scipy.stats import chi2, norm, spearmanr

from vmc import formula as F
from vmc.backends import CachedBackend, ScriptedBackend, make_backend
from vmc.elicit import decomposed, direct_point, direct_quantiles, pool_grids
from vmc.engine import simulate
from vmc.model import VMCModel
from vmc.quantiles import ElicitationError, QuantileDist, parse_quantile_dict, repair_quantiles
from vmc.recalibrate import (GRID, affine_at_bound, apply_cqr, crps_from_grid, crps_from_grids, fit_affine, fit_cqr)
from vmc.sampling import correlate, nearest_correlation, spearman_to_pearson, uniforms
from vmc.scoring import cooke_calibration, crps_normal, crps_samples, interval_score, pinball, pit

P5 = np.array([0.05, 0.25, 0.5, 0.75, 0.95])


def lq(median, sigma_log):
    return {str(int(p * 100)): float(median * np.exp(sigma_log * norm.ppf(p))) for p in P5}


VARS = [{"name": "a", "lower_bound": 0, "quantiles": lq(10, 0.4)}, {"name": "b", "lower_bound": 0, "quantiles": lq(5, 0.4)}]


# ---------- formula ----------

def test_min_and_max_take_any_number_of_arguments_and_leave_inputs_alone():
    a, b, c = np.array([5.0, 6.0, 7.0]), np.array([1.0, 9.0, 2.0]), np.array([3.0, 3.0, 3.0])
    env = {"a": a.copy(), "b": b.copy(), "c": c.copy()}
    got = F.evaluate(F.parse("min(a, b, c) + max(a, b, c)", {"a", "b", "c"}), env)
    assert np.array_equal(got, np.minimum(np.minimum(a, b), c) + np.maximum(np.maximum(a, b), c))
    assert all(np.array_equal(env[k], v) for k, v in (("a", a), ("b", b), ("c", c)))  # numpy's out= must not be reachable


@pytest.mark.parametrize("bad", ["log(a, b)", "sqrt(a, b)", "exp(a, 2)", "abs(a, b)", "max(a)", "min()", "log()",
                                 "log", "a * max", "foo(a)", "1e400 * a", "+".join(["a"] * 600)])
def test_formula_rejects_wrong_arity_bare_function_names_and_oversize(bad):
    with pytest.raises(F.FormulaError):
        F.parse(bad, {"a", "b"})


def test_variable_may_not_be_named_like_a_function():
    with pytest.raises(F.FormulaError):
        F.parse("max * b", {"max", "b"})
    with pytest.raises(ElicitationError):
        VMCModel.from_dict({"formula": "max * b", "variables": [{"name": "max", "quantiles": lq(10, 0.3)}, VARS[1]]})


def test_constant_overflow_gives_inf_not_an_exception():
    out = F.evaluate(F.parse("9**9**9 * a", {"a"}), {"a": np.array([1.0, 2.0])})
    assert np.all(np.isinf(out))


# ---------- quantiles ----------

def test_metalog_matches_the_five_term_keelin_formula_between_the_points():
    # Build values from the formula written out here, independently of the library:
    # M(y) = a1 + a2 L + a3 (y - .5) L + a4 (y - .5) + a5 (y - .5)^2, with L = ln(y / (1 - y)).
    a = np.array([1.0, 0.5, 0.2, 0.3, 0.4])
    M = lambda y: a[0] + a[1] * np.log(y / (1 - y)) + a[2] * (y - 0.5) * np.log(y / (1 - y)) + a[3] * (y - 0.5) + a[4] * (y - 0.5) ** 2
    d = QuantileDist(P5, M(P5), lower=None)
    assert d.method == "metalog"
    u = np.array([0.02, 0.1, 0.4, 0.6, 0.9, 0.98])
    assert np.allclose(d.ppf(u), M(u), atol=1e-9)        # a wrong fifth basis term changes these
    assert np.allclose(d.ppf(P5), M(P5), atol=1e-11)     # exact through the elicited points


def test_quantile_keys_as_percent_or_fraction_mean_the_same_thing():
    pct = parse_quantile_dict({"5": 1, "25": 2, "50": 3, "75": 4, "95": 5}, require_standard=True)
    frac = parse_quantile_dict({"0.05": 1, "0.25": 2, "0.5": 3, "0.75": 4, "0.95": 5}, require_standard=True)
    assert np.allclose(pct[0], frac[0]) and np.allclose(pct[0], P5) and np.allclose(pct[1], frac[1])


@pytest.mark.parametrize("q", [{"5": 1, "50": 3, "95": 5}, {"10": 1, "25": 2, "50": 3, "75": 4, "90": 5},
                               {"p5": 1, "25": 2, "50": 3, "75": 4, "95": 5}, {"5": "1,000", "25": 2, "50": 3, "75": 4, "95": 5},
                               {"5": True, "25": 2, "50": 3, "75": 4, "95": 5}, {}, None, [1, 2, 3]])
def test_replies_without_exactly_the_five_quantiles_are_invalid(q):
    with pytest.raises(ElicitationError):
        parse_quantile_dict(q, require_standard=True)


@pytest.mark.parametrize("vals", [[0, 2, 3, 4, 5], [-2, -1, 3, 4, 5]])
def test_values_at_or_below_the_bound_are_not_repaired_into_a_fake_tail(vals):
    p, v, notes = repair_quantiles(P5, vals, 0.0)
    assert np.array_equal(v, np.array(vals, float)) and "values raised above lower bound" not in notes
    with pytest.raises(ElicitationError):
        QuantileDist(p, v, lower=0.0)


# ---------- sampling ----------

def test_spearman_conversion_is_needed_to_hit_the_target():
    # Without r = 2 sin(pi rho / 6) the achieved rank correlation would be 0.562, not 0.58.
    rho = 0.58
    S = np.array([[1, rho], [rho, 1]])
    u, _ = correlate(uniforms(2**17, 2, "sobol", 3), S)
    got = spearmanr(u[:, 0], u[:, 1]).statistic
    assert got == pytest.approx(rho, abs=0.004)
    assert abs(6 / np.pi * np.arcsin(rho / 2) - rho) > 0.015  # what omitting the conversion would cost


def test_spearman_to_pearson_inverts_the_bivariate_normal_identity():
    for rho in (-0.9, -0.3, 0.2, 0.7):
        assert 6 / np.pi * np.arcsin(float(spearman_to_pearson(rho)) / 2) == pytest.approx(rho, abs=1e-12)


def test_repaired_matrix_is_a_real_correlation_matrix_close_to_the_request():
    r = spearman_to_pearson(np.array([[1, 0.9, 0.9], [0.9, 1, -0.9], [0.9, -0.9, 1]]))
    np.fill_diagonal(r, 1.0)
    fixed, repaired = nearest_correlation(r)
    assert repaired and np.allclose(np.diag(fixed), 1) and np.allclose(fixed, fixed.T)
    assert np.linalg.eigvalsh(fixed).min() > 0
    # the nearest correlation matrix for this symmetric case is known: off-diagonals +-0.5
    assert np.allclose(np.abs(fixed[np.triu_indices(3, 1)]), 0.5, atol=1e-6)
    assert np.sign(fixed[0, 1]) == 1 and np.sign(fixed[1, 2]) == -1


# ---------- engine ----------

def test_non_positive_draws_are_dropped_and_counted():
    m = VMCModel.from_dict({"formula": "a - b", "variables": VARS})
    res = simulate(m, n=2**12)
    assert res.n_dropped > 0 and len(res.samples) + res.n_dropped == 2**12 and np.all(res.samples > 0)
    assert all(len(x) == len(res.samples) for x in res.inputs.values())


def test_reported_monte_carlo_error_matches_the_real_scatter():
    m = VMCModel.from_dict({"formula": "x", "variables": [{"name": "x", "lower_bound": 0, "quantiles": lq(100, 0.5)}]})
    n = 2**12
    medians = [np.log10(np.median(simulate(m, n=n, method="mc", seed=s, replicates=1).samples)) for s in range(200)]
    actual = np.std(medians, ddof=1)
    reported = np.mean([simulate(m, n=n, method="mc", seed=s, replicates=16).median_se_log10 for s in range(20)])
    assert 0.6 < reported / actual < 1.6        # a reported error 10x too small (or large) fails
    assert actual == pytest.approx(1.2533 * (0.5 / np.log(10)) / np.sqrt(n), rel=0.2)   # textbook sd of a median


# ---------- scoring ----------

def test_cooke_score_matches_a_hand_computation():
    # 20 items, bin counts (3, 7, 7, 3) against p = (.05, .45, .45, .05):
    # 2 N sum s ln(s / p) = 40 * (2 * .15 ln 3 + 2 * .35 ln(.35 / .45)) = 6.1465, 3 degrees of freedom
    y = np.array([-2.0] * 3 + [-0.5] * 7 + [0.5] * 7 + [2.0] * 3)
    r = cooke_calibration(np.full(20, -1.0), np.full(20, 0.0), np.full(20, 1.0), y)
    assert r["bin_freq"] == [0.15, 0.35, 0.35, 0.15]
    assert r["stat"] == pytest.approx(6.14654, abs=1e-4)
    assert r["score"] == pytest.approx(chi2.sf(6.14654, 3), abs=1e-6) == pytest.approx(0.10469, abs=1e-4)


def test_pinball_weights_are_not_symmetric():
    assert pinball({0.9: 0.0}, 1.0) == pytest.approx(0.9) and pinball({0.9: 0.0}, -1.0) == pytest.approx(0.1)


def test_interval_score_charges_two_over_alpha_for_a_miss():
    assert interval_score(0, 1, 0.5, 0.1) == pytest.approx(1.0)
    assert interval_score(0, 1, 2, 0.1) == pytest.approx(21.0) and interval_score(0, 1, -0.5, 0.1) == pytest.approx(11.0)


def test_pit_is_the_share_of_the_forecast_below_the_truth():
    assert pit(np.array([1.0, 2.0, 3.0, 4.0]), 1.5) == 0.25


def test_crps_identity_against_the_double_sum_definition():
    rng = np.random.default_rng(0)
    for _ in range(50):
        x, y = rng.standard_t(3, int(rng.integers(1, 40))), rng.normal() * 3
        brute = np.mean(np.abs(x - y)) - 0.5 * np.mean(np.abs(x[:, None] - x[None, :]))
        assert crps_samples(x, y) == pytest.approx(brute, abs=1e-12)


@pytest.mark.parametrize("sd", [0.2, 1.0, 3.0])
@pytest.mark.parametrize("z", [0.0, 1.0, 3.0, 6.0])
def test_grid_crps_reads_between_0_3_and_1_2_percent_high(sd, z):
    # narrow or wide, truth at the centre or far outside: the same relative excess
    ratio = crps_from_grid(sd * norm.ppf(GRID), z * sd) / crps_normal(0.0, sd, z * sd)
    assert 1.003 < ratio < 1.012


# ---------- recalibration ----------

def test_cqr_uses_the_ceil_n_plus_1_times_level_th_score():
    def scores_to_grids(s):  # an interval of zero width at 0, so the score is |y|
        return np.zeros((len(s), 99)), np.asarray(s, float)
    for n, k in ((9, 9), (19, 18), (39, 36), (99, 90)):
        G, y = scores_to_grids(np.arange(1, n + 1))
        assert fit_cqr(G, y, 0.9) == k           # ceil((n + 1) * 0.9)-th smallest of 1..n
    G, y = scores_to_grids(np.arange(1, 9))
    assert fit_cqr(G, y, 0.9) == float("inf")    # 8 items cannot guarantee 90%
    lo, hi = apply_cqr(np.linspace(-1, 1, 99), 0.9, 0.5)
    assert (lo, hi) == pytest.approx((np.linspace(-1, 1, 99)[4] - 0.5, np.linspace(-1, 1, 99)[94] + 0.5))


def _fit_affine_exhaustive(G, y):
    scales = np.exp(np.linspace(np.log(0.5), np.log(20), 120))
    shifts = np.linspace(-1.5, 1.5, 61)
    m, yy, p = G[:, [49]], y[:, None], GRID[None, :]
    best = (np.inf, 0.0, 1.0)
    for s in scales:
        base = m + s * (G - m)
        for b in shifts:
            c = 2 * np.maximum(p * (yy - base - b), (p - 1) * (yy - base - b)).mean()
            if c < best[0]:
                best = (c, b, s)
    return float(best[1]), float(best[2])


def test_affine_fit_returns_the_same_grid_point_as_an_exhaustive_search():
    rng = np.random.default_rng(11)
    for _ in range(12):
        n = int(rng.integers(25, 120))
        mu = rng.normal(0, 3, n)
        G = np.stack([m + rng.uniform(0.1, 1.5) * norm.ppf(GRID) for m in mu])
        y = mu + rng.normal(0, 1, n) + rng.uniform(-2, 2) + rng.standard_t(2, n) * rng.uniform(0, 2)
        assert fit_affine(G, y) == pytest.approx(_fit_affine_exhaustive(G, y), abs=1e-12)


def test_vectorized_crps_equals_the_one_at_a_time_version():
    rng = np.random.default_rng(12)
    G = np.sort(rng.normal(0, 2, (30, 99)), axis=1)
    y = rng.normal(0, 3, 30)
    assert np.array_equal(crps_from_grids(G, y), np.array([crps_from_grid(g, t) for g, t in zip(G, y)]))


def test_affine_fit_on_the_edge_of_its_search_range_is_flagged():
    rng = np.random.default_rng(0)
    mu = rng.normal(0, 3, 200)
    grids = np.stack([m + 0.01 * norm.ppf(GRID) for m in mu])      # absurdly narrow: needs a scale near 100
    b, s = fit_affine(grids, mu + rng.normal(0, 1, 200))
    assert affine_at_bound(b, s) == ["scale"]
    assert affine_at_bound(0.2, 2.0) == [] and affine_at_bound(1.5, 2.0) == ["shift"]


# ---------- pooling ----------

def test_mixture_pool_matches_the_exact_mixture_of_two_normals():
    pooled = pool_grids([norm.ppf(GRID), 3 + norm.ppf(GRID)], "mixture")
    exact = np.array([brentq(lambda x: 0.5 * norm.cdf(x) + 0.5 * norm.cdf(x - 3) - p, -20, 20) for p in GRID])
    assert np.allclose(pooled, exact, atol=2e-3)                   # including the 1st and 99th percentiles


def test_mixture_pool_of_three_unequal_members_is_the_average_of_their_cdfs():
    mus, sds = (0.0, 1.0, 5.0), (1.0, 0.3, 2.0)
    pooled = pool_grids([m + s * norm.ppf(GRID) for m, s in zip(mus, sds)], "mixture")
    exact = np.array([brentq(lambda x: np.mean([norm.cdf((x - m) / s) for m, s in zip(mus, sds)]) - p, -40, 40) for p in GRID])
    assert np.allclose(pooled, exact, atol=3e-3)
    assert np.allclose(pool_grids([m + s * norm.ppf(GRID) for m, s in zip(mus, sds)], "vincent"), np.mean(mus) + np.mean(sds) * norm.ppf(GRID))


def test_pooling_identical_members_returns_that_member():
    g = 0.7 * norm.ppf(GRID) + 2
    assert np.allclose(pool_grids([g] * 5, "mixture"), g, atol=1e-6)


# ---------- elicitation ----------

def _reply_sequence(replies):
    it = iter(replies)
    return ScriptedBackend(lambda prompt, idx: next(it))


def test_direct_path_reads_fraction_keys_like_the_decomposition_path():
    a = direct_quantiles(ScriptedBackend(lambda p, i: json.dumps({"quantiles": lq(50, 0.3)})), "q?", "")
    frac = {str(p): v for p, v in zip(P5, lq(50, 0.3).values())}
    b = direct_quantiles(ScriptedBackend(lambda p, i: json.dumps({"quantiles": frac})), "q?", "")
    assert a["ok"] and b["ok"] and np.allclose(a["grid"], b["grid"])
    assert 10 ** a["grid"][49] == pytest.approx(50, rel=1e-6)


@pytest.mark.parametrize("reply", ['{"estimate": NaN}', '{"estimate": Infinity}', '{"estimate": -3}', '{"estimate": true}',
                                   '{"estimate": "about 5 million"}', '{"other": 1}', "[1, 2]"])
def test_point_estimates_must_be_finite_and_positive(reply):
    out = direct_point(ScriptedBackend(lambda p, i: reply), "q?", "")
    assert not out["ok"] and out["attempts"] == 2 and len(out["errors"]) == 2


def test_an_invalid_reply_gets_one_fresh_attempt_for_every_method():
    bad_q = json.dumps({"quantiles": {"5": 1, "50": 3, "95": 5}})
    good_q = json.dumps({"quantiles": lq(50, 0.3)})
    out = direct_quantiles(_reply_sequence([bad_q, good_q]), "q?", "")
    assert out["ok"] and out["attempts"] == 2 and len(out["errors"]) == 1
    bad_v = json.dumps({"variables": VARS, "formula": "a * zzz"})
    good_v = json.dumps({"variables": VARS, "formula": "a * b", "answer_quantiles": lq(48, 0.2)})
    out = decomposed(_reply_sequence([bad_v, good_v]), "q?", "", n=2**10)
    assert out["ok"] and out["attempts"] == 2 and "FormulaError" in out["errors"][0]
    out = decomposed(_reply_sequence([bad_v, bad_v]), "q?", "", n=2**10)
    assert not out["ok"] and out["attempts"] == 2


def test_all_readings_of_a_decomposition_come_from_one_reply():
    calls = []
    def fn(prompt, idx):
        calls.append(idx)
        return json.dumps({"variables": VARS, "formula": "a * b", "correlations": [{"a": "a", "b": "b", "spearman": 0.5}],
                           "answer_quantiles": lq(48, 0.2)})
    out = decomposed(ScriptedBackend(fn), "q?", "", n=2**12, also_piecewise=True)
    assert calls == [0] and out["ok"]
    assert all(out[k] is not None for k in ("grid", "grid_independent", "grid_self", "grid_pw"))
    w = lambda g: g[94] - g[4]
    assert w(out["grid"]) > w(out["grid_independent"])
    d = direct_quantiles(ScriptedBackend(lambda p, i: json.dumps({"quantiles": lq(50, 0.3)})), "q?", "", also_piecewise=True)
    assert d["grid_pw"] is not None and np.allclose(d["grid"][4:95], d["grid_pw"][4:95], atol=0.02)


def test_a_malformed_correlation_is_ignored_and_recorded_not_fatal():
    reply = json.dumps({"variables": VARS, "formula": "a * b",
                        "correlations": [{"a": "a", "b": "b", "spearman": "high"}, {"a": "a", "b": "zzz", "spearman": 0.5}, 7]})
    out = decomposed(ScriptedBackend(lambda p, i: reply), "q?", "", n=2**10)
    assert out["ok"] and len(out["warnings"]) == 3 and out["grid_self"] is None and "answer_quantiles" in out["self_error"]
    assert np.allclose(out["grid"], out["grid_independent"])


def test_a_simulation_that_loses_most_of_its_draws_is_a_failed_forecast():
    reply = json.dumps({"variables": VARS, "formula": "b - a"})          # about 89% of draws are negative
    out = decomposed(ScriptedBackend(lambda p, i: reply), "q?", "", n=2**12)
    assert not out["ok"] and "draws" in " ".join(out["errors"])
    kept = decomposed(ScriptedBackend(lambda p, i: json.dumps({"variables": VARS, "formula": "a - b"})), "q?", "", n=2**12)
    assert kept["ok"] and 0.05 < kept["drop_share"] < 0.2              # some dropped: kept, and the share is recorded


def test_an_input_with_a_zero_quantile_fails_instead_of_growing_a_nine_order_tail():
    v = [{"name": "a", "quantiles": {"5": 0, "25": 2, "50": 3, "75": 4, "95": 5}}, VARS[1]]
    out = decomposed(ScriptedBackend(lambda p, i: json.dumps({"variables": v, "formula": "a * b"})), "q?", "", n=2**10)
    assert not out["ok"] and "lower bound" in " ".join(out["errors"])


# ---------- cache ----------

class _Meta:
    name, config_key = "fake:model", "max_tokens=16000"

    def __init__(self):
        self.calls = 0

    def complete_with_meta(self, system, prompt, temperature, sample_index=0):
        self.calls += 1
        time.sleep(0.03)
        return f"reply {self.calls}", {"served_model": "fake-model-2026", "stop_reason": "end_turn", "input_tokens": 10, "output_tokens": 5}


def test_cache_key_covers_request_settings_and_replay_reads_them_back(tmp_path):
    inner = _Meta()
    live = CachedBackend(inner, tmp_path / "c.jsonl")
    assert live.complete("s", "p", 0.0, 0) == "reply 1" and live.complete("s", "p", 0.0, 0) == "reply 1"
    other = _Meta()
    other.config_key = "max_tokens=2000"
    assert CachedBackend(other, tmp_path / "c.jsonl").key("s", "p", 0.0, 0) != live.key("s", "p", 0.0, 0)
    replay = make_backend("replay", str(tmp_path / "c.jsonl"))       # name and settings come from the file
    assert replay.complete("s", "p", 0.0, 0) == "reply 1"
    assert replay.served_models() == {"fake-model-2026": 1}
    assert replay.usage() == {"calls": 1, "input_tokens": 10, "output_tokens": 5, "stop_reasons": {"end_turn": 1}}
    rec = json.loads((tmp_path / "c.jsonl").read_text().splitlines()[0])
    assert "prompt" not in rec and rec["meta"]["served_model"] == "fake-model-2026"   # replies and hashes only


def test_identical_requests_from_several_threads_are_sent_once(tmp_path):
    inner = _Meta()
    live = CachedBackend(inner, tmp_path / "c.jsonl")
    got = []
    ts = [threading.Thread(target=lambda: got.append(live.complete("s", "same", 0.0, 0))) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert inner.calls == 1 and set(got) == {"reply 1"}
    assert len((tmp_path / "c.jsonl").read_text().splitlines()) == 1
    assert make_backend("replay", str(tmp_path / "c.jsonl")).complete("s", "same", 0.0, 0) == "reply 1"


# ---------- Anthropic backend, offline ----------

def test_anthropic_backend_sends_no_sampling_settings_and_waits_out_transient_errors(monkeypatch, tmp_path):
    anthropic = pytest.importorskip("anthropic")
    import types

    import httpx2

    from vmc import backends as B

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setattr(B.time, "sleep", lambda s: None)
    be = B.AnthropicBackend("claude-sonnet-5-5")
    assert be.temperature_supported is False and "max_tokens=16000" in be.config_key
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    seen = []

    def create(**kw):
        seen.append(set(kw))
        if len(seen) == 1:
            raise anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=req, headers={"retry-after": "1"}), body=None)
        if len(seen) == 2:
            raise anthropic.APIStatusError("overloaded", response=httpx2.Response(529, request=req), body=None)
        block = lambda t, text="": types.SimpleNamespace(type=t, text=text)
        return types.SimpleNamespace(content=[block("thinking"), block("text", '{"estimate": 42}')], model="claude-sonnet-5-5",
                                     stop_reason="end_turn", usage=types.SimpleNamespace(input_tokens=77, output_tokens=345))

    be.client = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
    cached = CachedBackend(be, tmp_path / "c.jsonl")
    assert cached.complete("s", "p", 0.0, 0) == '{"estimate": 42}'            # thinking blocks are skipped
    assert len(seen) == 3 and all(s == {"model", "max_tokens", "system", "messages"} for s in seen)   # no temperature, ever
    assert cached.usage()["output_tokens"] == 345 and cached.served_models() == {"claude-sonnet-5-5": 1}

    def bad(**kw):
        raise anthropic.BadRequestError("no", response=httpx2.Response(400, request=req), body=None)

    be.client = types.SimpleNamespace(messages=types.SimpleNamespace(create=bad))
    with pytest.raises(anthropic.BadRequestError):                              # a retry cannot fix this one
        cached.complete("s", "other", 0.0, 0)
