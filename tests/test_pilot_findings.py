"""What the pilot of 2026-11-29 showed, pinned down. The pilot's stored replies
(results/pilot_cache.jsonl; three questions that are not in the dataset) are
the test data where they exist."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

from vmc.backends import ScriptedBackend
from vmc.elicit import direct_quantiles, extract_json

PILOT = Path(__file__).resolve().parents[1] / "results/pilot_cache.jsonl"

# The shape of the one pilot reply the parser could not read: reasoning, an
# answer with a slip in it, a correction, and the answer again.
SELF_CORRECTED = """About 40 million people at roughly 10 kg each.

{"quantiles": {"5": 2.3e8, "25": 3.971e8, "50": 3.8e8, "75": 4.3e8, "95": 6e8}}

Correction: the 25th percentile must be below the median, so I set it to 3.3e8.

{"quantiles": {"5": 2.3e8, "25": 3.3e8, "50": 3.8e8, "75": 4.3e8, "95": 6e8}}"""


def old_extract_json(text):
    """The parser as it was during the pilot, kept here as the reference."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in reply")
    return json.loads(text[start:end + 1])


def test_a_reply_that_corrects_itself_is_read_as_the_answer_it_ended_on():
    with pytest.raises(ValueError):
        old_extract_json(SELF_CORRECTED)
    assert extract_json(SELF_CORRECTED)["quantiles"]["25"] == 3.3e8
    r = direct_quantiles(ScriptedBackend(lambda prompt, idx: SELF_CORRECTED), "q", "kg")
    assert r["ok"] and r["attempts"] == 1 and r["repairs"] == []       # no second call, and nothing had to be re-sorted
    assert r["point"] == pytest.approx(3.8e8, rel=1e-6)


HAND_WRITTEN = ['{"estimate": 3}', 'Sure! {"estimate": 3} hope that helps', '```json\n{"estimate": 3}\n```',
                'Reasoning first.\n\n```json\n{"a": {"b": [1, {"c": 2}]}, "formula": "x * y"}\n```',
                '{"quantiles": {"5": 1, "25": 2, "50": 3, "75": 4, "95": 5}}\n']


def test_every_reply_the_old_parser_read_is_read_the_same_way():
    replies = list(HAND_WRITTEN)
    if PILOT.exists():
        replies += [json.loads(line)["response"] for line in PILOT.read_text().splitlines()]
    read_before = 0
    for text in replies:
        try:
            before = old_extract_json(text)
        except ValueError:
            continue
        read_before += 1
        assert extract_json(text) == before
    assert read_before >= len(HAND_WRITTEN)
    if PILOT.exists():                                                  # 40 replies, one of which the old parser refused
        assert (len(replies) - len(HAND_WRITTEN), len(replies) - read_before) == (40, 1)


def test_braces_that_are_not_json_are_skipped():
    assert extract_json('The set {a, b} has two members. {"estimate": 5}') == {"estimate": 5}
    assert extract_json('{"estimate": 5} where {x} stands for the unknown') == {"estimate": 5}
    assert extract_json('First {"estimate": 1}, on reflection {"estimate": 2}.') == {"estimate": 2}


@pytest.mark.parametrize("text", ["", "no braces at all", '{"estimate": }', "{not json}", "a } b { c"])
def test_a_reply_without_a_json_object_is_invalid(text):
    with pytest.raises(ValueError, match="no JSON object"):
        extract_json(text)


def test_a_broken_object_is_not_rescued_by_a_piece_of_itself():
    broken = '{"quantiles": {"5": 1, "25": 2, "50": 3, "75": 4, "95": 5},}'   # trailing comma: the whole is not JSON
    assert extract_json(broken) == {"5": 1, "25": 2, "50": 3, "75": 4, "95": 5}  # only the inner piece parses ...
    r = direct_quantiles(ScriptedBackend(lambda prompt, idx: broken), "q", "", retries=0)
    assert not r["ok"] and r["errors"][0].startswith("invalid")                 # ... and it is not a forecast


def test_pilot_replies_all_parse_and_none_used_hidden_thinking():
    if not PILOT.exists():
        pytest.skip("pilot cache not present")
    recs = [json.loads(line) for line in PILOT.read_text().splitlines()]
    assert len(recs) == 40 and {r["meta"]["stop_reason"] for r in recs} == {"end_turn"}
    assert {r["meta"]["served_model"] for r in recs} == {"claude-sonnet-5-5"}
    assert sum(r["meta"]["thinking_tokens"] for r in recs) == 0
    shapes = [set(extract_json(r["response"])) for r in recs]
    assert all(s >= {"estimate"} or s >= {"quantiles"} or s >= {"variables", "formula"} for s in shapes)
    with_reasoning = sum(r["response"].find("{") > 20 for r in recs)
    assert with_reasoning == 28                                          # most replies argue in plain text before the JSON
    assert np.isfinite([r["meta"]["output_tokens"] for r in recs]).all()


def test_reply_statistics_of_the_pilot():
    import sys

    sys.path.insert(0, str(PILOT.parents[1] / "scripts"))
    import reply_stats

    if not PILOT.exists():
        pytest.skip("pilot cache not present")
    s = reply_stats.stats(PILOT)
    assert (s["replies"], s["second_attempts"], s["thinking_tokens"], s["replies_with_redacted_passages"]) == (40, 1, 0, 0)
    kinds = s["by_kind"]
    assert {k: v["replies"] for k, v in kinds.items()} == {"decomposition": 18, "direct quantiles": 19, "point": 3}
    assert kinds["direct quantiles"]["share_with_text_before_the_answer"] == 1.0
    assert kinds["decomposition"]["share_with_text_before_the_answer"] == pytest.approx(6 / 18, abs=1e-3)
    assert reply_stats.kind("I cannot answer that.") == "no answer"
