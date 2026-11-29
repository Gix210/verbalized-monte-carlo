"""Tests of the audit, the frozen item list, the forecasting loop and the
analysis, added by the independent review (2026-11-29)."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
for sub in ("eval", "scripts"):
    sys.path.insert(0, str(ROOT / sub))

import analyze as A  # noqa: E402
import audit_fermi as AU  # noqa: E402
import freeze_items as FZ  # noqa: E402
import run_eval as RE  # noqa: E402
from synthetic_study import SimForecaster  # noqa: E402
from vmc.backends import ScriptedBackend  # noqa: E402
from vmc.recalibrate import GRID  # noqa: E402

Z = norm.ppf(GRID)
FERMI = Path(os.environ.get("FERMI_DIR", ROOT.parent / "fermi"))


def make_rows(n_cal=80, n_test=160, seed=0, vmc_gain=1.0, fail=None):
    """Synthetic forecast rows. Direct methods share one median, VMC methods
    another; both state half their true spread. `fail(i, hard)` -> bool marks
    VMC forecasts that are missing."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_cal + n_test):
        y = rng.normal(5, 4)
        hard = rng.random() < 0.3
        sd_d, sd_v = (1.2, 2.5 * vmc_gain) if hard else (0.6, 0.6 * vmc_gain)
        gd = y + rng.normal(0, sd_d) + 0.5 * sd_d * Z
        gv = y + rng.normal(0, sd_v) + 0.5 * sd_v * Z
        f = {m: {"ok": True, "grid": (gd if m.startswith("dq") else gv).tolist()} for m in A.DIST_METHODS}
        f["point"] = {"ok": True, "point": float(10 ** gd[49])}
        if fail and fail(i, hard):
            for m in ("vmc", "vmc_ind", "vmc_self", "vmc_pw", "vmc_ens"):
                f[m] = {"ok": False, "errors": ["x"]}
        rows.append({"id": f"s:{i}", "split": "calibration" if i < n_cal else "test", "y": float(10 ** y),
                     "n_facts": 2 + i % 3, "suspect": i % 7 == 0, "forecasts": f})
    return rows


META = {"backend": "test", "prompt_version": "t", "k": 5}


# ---------- statistics ----------

def test_bootstrap_p_value_never_exceeds_one_and_agrees_with_its_interval():
    assert A.paired_bootstrap(np.ones(50), np.ones(50))[3] == 1.0
    assert A.paired_bootstrap(np.array([0, 0, 0, 0, 1, -1, 0, 0, 0, 0.0]), np.zeros(10))[3] <= 1.0
    rng = np.random.default_rng(1)
    for shift in (0.0, 0.1, 0.25, 0.5):
        for _ in range(10):
            a = rng.normal(shift, 1, 120)
            _, lo, hi, p = A.paired_bootstrap(a, np.zeros(120), n_boot=4000)
            assert (lo > 0 or hi < 0) == (p < 0.05)


def test_bootstrap_interval_covers_the_true_mean_about_95_percent_of_the_time():
    rng = np.random.default_rng(2)
    hits = 0
    for _ in range(400):
        a = rng.standard_t(4, 100) + 0.1
        _, lo, hi, _ = A.paired_bootstrap(a, np.zeros(100), n_boot=1000, seed=int(rng.integers(1 << 30)))
        hits += lo <= 0.1 <= hi
    assert 0.91 <= hits / 400 <= 0.985          # an 80% interval would land near 0.80


def test_holm_caps_at_one_and_is_monotone():
    adj = A.holm(np.array([0.01, 0.04, 0.03, 0.9]))
    assert np.allclose(adj, [0.04, 0.09, 0.09, 0.9])
    assert np.allclose(A.holm(np.array([0.6, 0.7])), [1.0, 1.0])


def test_verdict_is_read_from_the_interval_only():
    v = lambda lo, hi: A.verdict({"ci95": [lo, hi]})
    assert v(-0.2, -0.01) == "a better" and v(0.01, 0.2) == "a worse" and v(-0.1, 0.1) == "no difference detected"
    assert v(-0.2, 0.0) == "no difference detected"     # touching zero is not a win


# ---------- analysis ----------

def test_planted_gain_is_found_and_no_gain_is_not():
    better = A.analyze(META, make_rows(seed=3, vmc_gain=0.6), n_boot=2000)
    assert better["h1"]["verdict"] == "a better" and better["h1"]["robust"]
    null = A.analyze(META, [dict(r, forecasts={**r["forecasts"], **{m: r["forecasts"]["dq"] for m in ("vmc", "vmc_pw")}})
                            for r in make_rows(seed=4)], n_boot=2000)
    assert null["contrasts"][0]["mean_diff_a_minus_b"] == 0 and null["h1"]["verdict"] == "no difference detected"


def test_recalibration_never_sees_the_test_answers():
    rows = make_rows(seed=5)
    base = A.analyze(META, json.loads(json.dumps(rows)), n_boot=200)
    for i, r in enumerate(rows):
        if r["split"] == "test":
            r["y"] *= 10.0 ** (4 + i % 9)       # wreck every test answer, each by a different amount
    moved = A.analyze(META, json.loads(json.dumps(rows)), n_boot=200)
    assert moved["recalibration"] == base["recalibration"]
    assert moved["climatology_width90_log10"] == base["climatology_width90_log10"]   # the fallback is built from calibration answers only
    assert moved["table"]["dq+recal"]["crps_mean"] > base["table"]["dq+recal"]["crps_mean"] + 3


def test_secondary_contrasts_carry_holm_adjusted_p_values_and_h1_does_not():
    o = A.analyze(META, make_rows(seed=6), n_boot=500)
    assert "p_holm" not in o["contrasts"][0] and len(o["contrasts"]) == 8
    raw = np.array([c["p_boot"] for c in o["contrasts"][1:]])
    assert np.allclose([c["p_holm"] for c in o["contrasts"][1:]], A.holm(raw))
    assert any(c["p_holm"] > c["p_boot"] + 1e-9 for c in o["contrasts"][1:])     # the correction really was applied


def test_a_method_cannot_gain_by_failing_on_the_items_where_it_would_lose():
    # VMC is much worse on hard items. If it also fails on them, the complete-case reading
    # hides those losses, while the all-items reading charges the fallback for each one.
    oracle = A.analyze(META, make_rows(seed=7), n_boot=2000)
    sel = A.analyze(META, make_rows(seed=7, fail=lambda i, hard: hard and i % 4 != 0), n_boot=2000)
    all_items = sel["h1"]["readings"]["all items (primary)"]
    cc = sel["h1"]["readings"]["complete case (rule as first registered)"]
    assert oracle["contrasts"][0]["mean_diff_a_minus_b"] > 0          # the truth: VMC is worse
    assert cc["mean_diff"] < all_items["mean_diff"] and cc["n"] < all_items["n"]
    assert all_items["verdict"] == "a worse"                          # failing did not help
    assert sel["table"]["vmc+recal"]["imputed"] == all_items["n"] - cc["n"] > 0
    assert sel["table"]["dq+recal"]["imputed"] == 0
    assert 0.15 < sel["failure_rate"]["vmc"] < 0.3


def test_every_reading_of_h1_is_reported_and_the_report_renders():
    o = A.analyze(META, make_rows(seed=8, fail=lambda i, hard: i % 25 == 0), n_boot=300)
    assert set(o["h1"]["readings"]) == {"all items (primary)", "items where both methods answered",
                                        "complete case (rule as first registered)", "piecewise tails on both sides",
                                        "without suspect labels"}
    assert o["h1"]["vmc_better_on"] + o["h1"]["direct_better_on"] + o["h1"]["ties"] == o["n_items"]["test"]
    md = A.to_markdown(o)
    assert "## Primary result (H1)" in md and "fallback" in md and "Holm" in md
    json.dumps(o, default=float)                                    # the JSON report must serialize


def test_too_few_items_is_an_error_not_a_number():
    assert "error" in A.analyze(META, make_rows(n_cal=5, n_test=30), n_boot=100)


def test_significant_digits_of_labels():
    assert [A._sig_digits(v) for v in (3e13, 1153.0, 0.5, 2.3e8, 12.7, 100000.0)] == [1, 4, 1, 2, 3, 1]


# ---------- stage-1 audit ----------

@pytest.mark.parametrize("text,num,unit", [("1.3e+9 km**3", 1.3e9, "km**3"), ("$52", 52.0, "USD"), ("58.5g", 58.5, "g"),
                                           ("1.60%", 1.6, "%"), ("$1.95 pound**-1", 1.95, "USD pound**-1"),
                                           ("3.20E+13", 3.2e13, ""), ("36,066", 36066.0, ""), ("1/4 cup", 0.25, "cup"),
                                           ("2.3 miles.", 2.3, "miles")])
def test_answers_split_into_number_and_unit(text, num, unit):
    assert AU.split_answer(text) == (pytest.approx(num), unit)


def _item(question, answer, facts, final):
    prog = "PROGRAM:" + "".join(f"=Q{i + 1}: q?" for i in range(len(facts))) + "".join(f"=A{i + 1}: {f}" for i, f in enumerate(facts))
    prog += "".join(f"=Q{i + 1} -> A{i + 1} | F{i + 1}" for i in range(len(facts))) + f"=P: {final}"
    return {"question": question, "answer": answer, "program": prog, "context": ""}


def test_audit_recomputes_programs_with_units():
    ok = AU.audit_item(_item("How far?", "6.3 miles", ["0.07 miles/min", "90 min"], "Mul (Q1, Q2)"))
    assert ok["status"] == "consistent" and abs(ok["log10_ratio"]) < 0.01 and ok["unit"] == "miles" and ok["kind"] == "decomposable"
    off = AU.audit_item(_item("How far?", "630 miles", ["0.07 miles/min", "90 min"], "Mul (Q1, Q2)"))
    assert off["status"] == "inconsistent" and off["log10_ratio"] == pytest.approx(2.0, abs=0.01)
    money = AU.audit_item(_item("How much?", "$52", ["25000", "480"], "Div (Q1, Q2)"))
    assert money["status"] == "consistent" and money["unit"] == "USD" and "currency" in money["unit_note"]
    people = AU.audit_item(_item("How dense?", "2 person * km ** -2", ["10 people", "5 km**2"], "Div (Q1, Q2)"))
    assert people["status"] == "consistent"                            # the dataset's own alias: people = person
    assert AU.audit_item(_item("x?", "6", ["1", "2", "3"], "Mul (Q1, Q2, Q3)"))["status"] == "uncompilable"
    assert AU.audit_item(_item("x?", "5", ["5"], "Q1"))["kind"] == "lookup"


def test_repeated_questions_share_a_hash_whatever_the_case_or_punctuation():
    assert AU.question_hash("How many ants fit in The Shard?") == AU.question_hash("how many ants  fit in the shard")
    assert AU.question_hash("How many ants?") != AU.question_hash("How many bees?")


# ---------- frozen list ----------

def test_repeated_questions_are_kept_once_and_the_test_copy_wins(tmp_path):
    row = lambda i, h, **kw: {"id": i, "status": "consistent", "kind": "decomposable", "qhash": h, **kw}
    audit = [row("train:0", "aa"), row("train:1", "bb"), row("val:0", "bb"), row("test:0", "aa"), row("test:1", "cc"),
             row("test:2", "cc"), row("test:3", "dd", status="inconsistent"), row("test:4", "ee", kind="lookup"),
             row("test:5", "ff"), row("train:2", "gg")]
    assert FZ.representatives(audit) == {"test:0": ["train:0", "test:0"], "train:1": ["train:1", "val:0"],
                                         "test:1": ["test:1", "test:2"], "test:5": ["test:5"], "train:2": ["train:2"]}
    (tmp_path / "a.json").write_text(json.dumps(audit))
    flags = [("test:0", "ok"), ("train:1", "suspect"), ("test:1", "bad_label"), ("test:5", "ill_posed"), ("train:2", "ok")]
    (tmp_path / "s.json").write_text(json.dumps([{"id": i, "flag": f, "reason": ""} for i, f in flags]))
    out = FZ.build(tmp_path / "a.json", tmp_path / "s.json")
    assert out["items"] == [{"id": "train:1", "split": "calibration", "suspect": True},
                            {"id": "train:2", "split": "calibration", "suspect": False},
                            {"id": "test:0", "split": "test", "suspect": False}]
    assert out["meta"]["dropped_stage2"] == {"bad_label": 1, "ill_posed": 1} and out["meta"]["n_test"] == 1


def test_committed_frozen_list_matches_the_committed_audits():
    built = FZ.build(ROOT / "data/fermi_audit.json", ROOT / "data/label_audit_stage2.json")
    assert built == json.loads((ROOT / "data/frozen_items.json").read_text())
    ids = [i["id"] for i in built["items"]]
    assert len(ids) == len(set(ids)) == built["meta"]["n_calibration"] + built["meta"]["n_test"]
    audit = {r["id"]: r for r in json.loads((ROOT / "data/fermi_audit.json").read_text())}
    hashes = [audit[i]["qhash"] for i in ids]
    assert len(hashes) == len(set(hashes))                              # no question twice, so none in both splits
    text = (ROOT / "data/fermi_audit.json").read_text() + (ROOT / "data/frozen_items.json").read_text()
    assert "question" not in json.loads((ROOT / "data/frozen_items.json").read_text())["items"][0] and "How many" not in text


@pytest.mark.skipif(not (FERMI / "data/realFP/test_realfp.json").exists(), reason="raw dataset not present")
def test_frozen_items_load_from_the_raw_dataset():
    items = RE.load_items(str(FERMI))
    meta = json.loads((ROOT / "data/frozen_items.json").read_text())["meta"]
    assert sum(i["split"] == "calibration" for i in items) == meta["n_calibration"]
    assert sum(i["split"] == "test" for i in items) == meta["n_test"]
    assert all(i["y"] > 0 and np.isfinite(i["y"]) and len(i["question"].split()) >= 4 for i in items)
    assert len({i["question"] for i in items}) == len(items)


# ---------- forecasting loop ----------

def test_forecast_rows_hold_no_question_text_and_no_answer():
    q = "How many widgets fit in a crate of unusual size"
    item = {"id": "test:9", "split": "test", "question": q, "unit": "", "y": 1234.5, "n_facts": 3, "suspect": False}
    row = RE.forecast_item(item, ScriptedBackend(SimForecaster({q: np.log10(1234.5)}, rho_claimed=0.3)), k=5)
    assert set(row) == {"id", "split", "n_facts", "suspect", "forecasts"} and set(row["forecasts"]) == set(RE.METHODS)
    assert all(row["forecasts"][m]["ok"] for m in RE.METHODS)
    blob = json.dumps(row)
    assert "widgets" not in blob and "1234.5" not in blob and "question" not in row["forecasts"]["vmc"]["model"]
    assert row["forecasts"]["vmc_ens"]["members_ok"] == 5 and row["forecasts"]["vmc"]["drop_share"] == 0.0
    assert row["forecasts"]["vmc"]["grid"] != row["forecasts"]["vmc_ind"]["grid"]      # a stated correlation is used


def test_simulated_forecaster_gives_both_methods_the_same_ensemble_jitter():
    q = "How many widgets fit in a crate of unusual size"
    f = SimForecaster({q: 3.0}, jitter=0.4)
    med = lambda reply, key: np.log10(json.loads(reply)[key]["50"])
    for s in (1, 2, 3):
        d0, d1 = (med(f(f"Question: {q}\n as quantiles", i), "quantiles") for i in (0, s * 100))
        v0, v1 = (med(f(f"Question: {q}\n by decomposition", i), "answer_quantiles") for i in (0, s * 100))
        assert d1 - d0 == pytest.approx(v1 - v0, abs=1e-9) and abs(d1 - d0) > 1e-6
