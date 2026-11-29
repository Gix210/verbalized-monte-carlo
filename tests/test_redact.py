"""scripts/redact_cache.py: question text is taken out of stored replies and
the forecasts stay exactly the same."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import redact_cache as R  # noqa: E402
from vmc.elicit import extract_json  # noqa: E402

QUESTIONS = ["How many gizmos does a sprocket factory ship in one ordinary year?",
             "Roughly what would every doodad stored inside one hangar weigh together?", "Weight of a typical thingamajig?", "Why?"]
GRAMS = R.ngrams_of(QUESTIONS)
Q5 = '{"5": 1, "25": 2, "50": 3, "75": 4, "95": 5}'


def test_words_split_on_everything_that_is_not_a_letter_or_digit():
    assert [w for w, _, _ in R.words("Mass_of all-the DOODADS (in a hangar)!")] == "mass of all the doodads in a hangar".split()
    assert R.blank("Would every_doodad STORED inside one hangar weigh more", GRAMS) == (f"{R.MARK} more", 1)   # case and _ ignored
    assert R.runs("what would every doodad stored outside", GRAMS) == []                 # five in a row is not enough


def test_a_restated_question_is_blanked_and_the_answer_is_untouched():
    reply = f'The question asks how many gizmos does a sprocket factory ship in one ordinary year. Roughly 1e4.\n\n{{"quantiles": {Q5}}}'
    out, info = R.redact_reply(reply, GRAMS)
    assert out == f'The question asks {R.MARK}. Roughly 1e4.\n\n{{"quantiles": {Q5}}}' and info["prose"] == 1
    assert extract_json(out) == extract_json(reply) and R.runs(out, GRAMS) == []
    untouched = f'About ten thousand a year.\n{{"quantiles": {Q5}}}'
    assert R.redact_reply(untouched, GRAMS) == (untouched, {"prose": 0, "free_text": 0, "prose_dropped": False})


def test_descriptions_are_blanked_but_names_numbers_and_formulas_never_change():
    answer = {"variables": [{"name": "doodad_mass", "description": "What would every doodad stored inside one hangar weigh, in kg",
                             "unit": "kg", "lower_bound": 0, "quantiles": json.loads(Q5)}],
              "formula": "doodad_mass * 2", "correlations": [{"a": "x", "b": "y", "spearman": 0.3,
                                                              "reason": "both follow what would every doodad stored inside one"}],
              "answer_quantiles": json.loads(Q5)}
    reply = "```json\n" + json.dumps(answer, indent=2) + "\n```"
    out, info = R.redact_reply(reply, GRAMS)
    got = extract_json(out)
    assert info == {"prose": 0, "free_text": 2, "prose_dropped": False} and R.runs(out, GRAMS) == []
    assert got["variables"][0]["description"] == f"{R.MARK}, in kg" and got["correlations"][0]["reason"] == f"both follow {R.MARK}"
    assert R.core(got) == R.core(answer) and got["formula"] == "doodad_mass * 2" and out.startswith("```json\n")


def test_question_words_in_a_name_are_reported_not_edited():
    answer = {"variables": [{"name": "every_doodad_stored_inside_one_hangar", "quantiles": json.loads(Q5)}],
              "formula": "every_doodad_stored_inside_one_hangar", "answer_quantiles": json.loads(Q5)}
    recs = [{"key": "k" * 64, "response": json.dumps(answer), "meta": {}}]
    out, report = R.redact_cache(recs, GRAMS)
    assert out[0]["response"] == recs[0]["response"] and report["left_over"] == 2 and report["left_over_keys"] == ["k" * 12]


def test_an_earlier_answer_in_the_prose_cannot_take_the_place_of_the_last_one():
    reply = ('{"estimate": 1} then, thinking about how many gizmos does a sprocket factory ship in one ordinary year, '
             '{"estimate": 2}')
    out, info = R.redact_reply(reply, GRAMS)
    assert extract_json(out) == {"estimate": 2} and R.runs(out, GRAMS) == [] and info["prose"] == 1


def test_if_blanking_the_prose_would_disturb_the_answer_the_prose_is_dropped():
    # contrived: the repeated passage runs across a stray brace, and blanking it would leave text that parses as an answer
    grams = R.ngrams_of(["alpha beta gamma delta epsilon zeta eta"])
    reply = 'alpha beta gamma {"estimate": 9, "x": "delta epsilon zeta eta ..." oops\n{"estimate": 2}'
    assert extract_json(reply) == {"estimate": 2}
    out, info = R.redact_reply(reply, grams)
    assert extract_json(out) == {"estimate": 2} and R.runs(out, grams) == []


def test_a_short_question_is_matched_only_when_repeated_whole():
    assert (("weight", "of", "a", "typical", "thingamajig") in GRAMS) and (("why",) not in GRAMS)
    out, info = R.redact_reply('Weight of a typical thingamajig? Perhaps 2 kg.\n{"estimate": 2}', GRAMS)
    assert out == f'{R.MARK}? Perhaps 2 kg.\n{{"estimate": 2}}' and info["prose"] == 1
    assert R.runs("the weight of a typical gadget, and why", GRAMS) == []        # four of its five words, and a one-word question


def test_a_reply_without_an_answer_is_still_cleaned():
    out, info = R.redact_reply("I cannot say how many gizmos does a sprocket factory ship in one ordinary year.", GRAMS)
    assert out == f"I cannot say {R.MARK}." and info["prose"] == 1


def test_whole_cache_report_and_file_scan(tmp_path):
    clean = {"key": "a" * 64, "response": f'Fine.\n{{"quantiles": {Q5}}}', "meta": {"served_model": "m"}, "sample_index": 0}
    dirty = {"key": "b" * 64, "meta": {"served_model": "m"}, "sample_index": 0,
             "response": f'Roughly what would every doodad stored inside one hangar weigh together? Let me think.\n{{"quantiles": {Q5}}}'}
    out, report = R.redact_cache([clean, dirty], GRAMS)
    assert out[0] == clean and out[1]["meta"] == {"served_model": "m", "redacted_passages": 1}
    assert (report["replies"], report["replies_changed"], report["passages_in_prose"], report["left_over"]) == (2, 1, 1, 0)
    raw, pub, other = tmp_path / "raw.jsonl", tmp_path / "pub.jsonl", tmp_path / "notes.txt"
    raw.write_text("".join(json.dumps(r) + "\n" for r in [clean, dirty]))
    pub.write_text("".join(json.dumps(r) + "\n" for r in out))
    other.write_text("how many gizmos does a sprocket\nfactory ship in one ordinary year")       # across a line break
    assert (R.scan_file(raw, GRAMS), R.scan_file(pub, GRAMS), R.scan_file(other, GRAMS)) == (1, 0, 1)
    tricky = tmp_path / "t.jsonl"                                        # an escaped apostrophe must not hide a passage
    tricky.write_text(json.dumps({"x": "it’s how many gizmos does a sprocket factory ship in one ordinary year"}) + "\n")
    assert "\\u2019" in tricky.read_text() and R.scan_file(tricky, GRAMS) == 1


def test_span_finder_agrees_with_the_parser_on_the_pilot_replies():
    pilot = ROOT / "results/pilot_cache.jsonl"
    if not pilot.exists():
        pytest.skip("pilot cache not present")
    for line in pilot.read_text().splitlines():
        text = json.loads(line)["response"]
        a, b = R.last_json_span(text)
        assert json.loads(text[a:b]) == extract_json(text)
        assert R.redact_reply(text, set()) == (text, {"prose": 0, "free_text": 0, "prose_dropped": False})


def test_forecast_comparison_ignores_only_the_run_record_and_free_text(tmp_path):
    import compare_forecasts as C

    def write(name, rows, meta):
        p = tmp_path / name
        p.write_text("".join(json.dumps(r) + "\n" for r in [{"meta": meta}] + rows))
        return p

    row = lambda i, desc, median: {"id": f"t:{i}", "forecasts": {"vmc": {"ok": True, "grid": [1.0, median, 3.0], "model": {
        "variables": [{"name": "x", "description": desc}], "correlations": [{"a": "x", "b": "y", "reason": desc}]}}}}
    a = write("a.jsonl", [row(0, "long text", 2.0), row(1, "more text", 2.5)], {"code_commit": "aaa"})
    b = write("b.jsonl", [row(1, R.MARK, 2.5), row(0, R.MARK, 2.0)], {"code_commit": "bbb"})        # other order, other free text
    assert C.compare(a, b) == {"rows_a": 2, "rows_b": 2, "only_in_a": 0, "only_in_b": 0, "differing": 0,
                               "first_differing_ids": [], "identical": True}
    c = write("c.jsonl", [row(0, "long text", 2.0), row(1, "more text", 2.5000001)], {})
    assert C.compare(a, c)["identical"] is False and C.compare(a, c)["first_differing_ids"] == ["t:1"]
    d = write("d.jsonl", [row(0, "long text", 2.0)], {})
    assert C.compare(a, d)["identical"] is False and C.compare(a, d)["only_in_a"] == 1
    assert C.compare(write("e.jsonl", [], {}), write("f.jsonl", [], {}))["identical"] is False       # two empty files prove nothing
