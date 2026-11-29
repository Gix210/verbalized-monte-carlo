"""Make a reply cache safe to publish: take out any passage that repeats a
dataset question word for word.

    python scripts/redact_cache.py --fermi-dir ../fermi --cache results/cache_sonnet.raw.jsonl \
        --out results/cache_sonnet.jsonl --check results/forecasts_sonnet.jsonl

The cache stores the model's replies, not the prompts. But a model often
restates the question before it answers, and the dataset's text is not ours
to redistribute. The rule here is the one used for every other file in the
repository: no run of six or more consecutive words from any dataset question.
A question of only four or five words counts as a run when it is repeated whole.

What is changed: such a run is replaced by "[...]" where it occurs in the
free text around a reply's answer, or in a "description" or "reason" string
inside the answer. Nothing else is touched. Names, numbers, formulas and
correlations are never edited, so every forecast computed from the redacted
cache is the same as from the raw one; the script checks this reply by reply
and refuses to write the output if it does not hold. If a run is found where
it may not be edited (a variable name, a formula), the script stops and says
so instead of guessing.

`--check FILE` scans further files with the same rule without changing them.
The exit code is 0 only if every output and every checked file is clean.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from vmc.elicit import extract_json  # noqa: E402

N = 6
SHORT = 4  # a question of SHORT to N - 1 words is matched as a whole
MARK = "[...]"
FREE_TEXT_KEYS = ("description", "reason")  # strings inside an answer that no computation reads
_WORD = re.compile(r"[a-z0-9]+")
_DECODER = json.JSONDecoder()


def words(text: str) -> list[tuple[str, int, int]]:
    """Lower-case words with their positions. Anything that is not a letter or
    a digit separates words, the underscore included, so a snake_case name
    counts as the words it is made of."""
    return [(m.group(), m.start(), m.end()) for m in _WORD.finditer(text.lower())]


def ngrams_of(questions, n: int = N) -> set[tuple[str, ...]]:
    """Every run of n consecutive words of every question, plus each question
    of SHORT to n - 1 words as a whole."""
    grams = set()
    for q in questions:
        w = [x[0] for x in words(q)]
        grams.update(tuple(w[i:i + n]) for i in range(len(w) - n + 1))
        if SHORT <= len(w) < n:
            grams.add(tuple(w))
    return grams


def runs(text: str, grams: set, n: int = N) -> list[tuple[int, int]]:
    """Character spans of the passages that repeat question text (see
    `ngrams_of`). Overlapping matches are merged into one span."""
    w = words(text)
    tokens = [x[0] for x in w]
    hit = [False] * len(w)
    for size in sorted({len(g) for g in grams}):
        for i in range(len(w) - size + 1):
            if tuple(tokens[i:i + size]) in grams:
                hit[i:i + size] = [True] * size
    spans, i = [], 0
    while i < len(w):
        if hit[i]:
            j = i
            while j + 1 < len(w) and hit[j + 1]:
                j += 1
            spans.append((w[i][1], w[j][2]))
            i = j + 1
        else:
            i += 1
    return spans


def blank(text: str, grams: set, n: int = N) -> tuple[str, int]:
    spans = runs(text, grams, n)
    for a, b in reversed(spans):
        text = text[:a] + MARK + text[b:]
    return text, len(spans)


def last_json_span(text: str) -> tuple[int, int] | None:
    """Where the last JSON object of a reply sits: the same scan as
    vmc.elicit.extract_json, returning the position instead of the object."""
    span, i = None, text.find("{")
    while i != -1:
        try:
            _, end = _DECODER.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
        else:
            span, i = (i, end), text.find("{", end)
    return span


def _blank_free_text(node, grams, n) -> int:
    """Redact the description and reason strings of a parsed answer in place."""
    count = 0
    if isinstance(node, dict):
        for k, v in node.items():
            if k in FREE_TEXT_KEYS and isinstance(v, str):
                node[k], c = blank(v, grams, n)
                count += c
            else:
                count += _blank_free_text(v, grams, n)
    elif isinstance(node, list):
        count += sum(_blank_free_text(v, grams, n) for v in node)
    return count


def core(node):
    """A parsed answer without its free-text strings: what the forecasts are computed from."""
    if isinstance(node, dict):
        return {k: core(v) for k, v in node.items() if k not in FREE_TEXT_KEYS}
    return [core(v) for v in node] if isinstance(node, list) else node


def _parsed(text: str):
    try:
        return core(extract_json(text))
    except ValueError:
        return None


def redact_reply(text: str, grams: set, n: int = N) -> tuple[str, dict]:
    """The reply with question passages taken out, and what was done to it.
    Raises ValueError if the result would not give the same forecast."""
    info = {"prose": 0, "free_text": 0, "prose_dropped": False}
    span = last_json_span(text)
    if span is None:
        out, info["prose"] = blank(text, grams, n)
        return out, info
    a, b = span
    head, body, tail = text[:a], text[a:b], text[b:]
    obj = json.loads(body)
    info["free_text"] = _blank_free_text(obj, grams, n)
    if info["free_text"]:
        body = json.dumps(obj, ensure_ascii=False)
    new_head, c1 = blank(head, grams, n)
    new_tail, c2 = blank(tail, grams, n)
    info["prose"] = c1 + c2
    out = new_head + body + new_tail
    if _parsed(out) != _parsed(text):  # the edit disturbed the answer: drop the surrounding text instead
        out, info["prose_dropped"] = (MARK + "\n" if head.strip() else "") + body, True
    if _parsed(out) != _parsed(text):
        raise ValueError("redaction would change the answer")
    return out, info


def redact_cache(records: list[dict], grams: set, n: int = N) -> tuple[list[dict], dict]:
    out = []
    report = {"replies": len(records), "replies_changed": 0, "passages_in_prose": 0, "passages_in_descriptions": 0,
              "replies_with_prose_dropped": 0, "left_over": 0, "left_over_keys": []}
    for rec in records:
        text, info = redact_reply(rec["response"], grams, n)
        new = dict(rec)
        if text != rec["response"]:
            new["response"] = text
            new["meta"] = {**(rec.get("meta") or {}), "redacted_passages": info["prose"] + info["free_text"]}
            report["replies_changed"] += 1
        report["passages_in_prose"] += info["prose"]
        report["passages_in_descriptions"] += info["free_text"]
        report["replies_with_prose_dropped"] += info["prose_dropped"]
        left = len(runs(text, grams, n))
        if left:  # only possible where nothing may be edited: a name, a formula, a unit
            report["left_over"] += left
            report["left_over_keys"].append(rec["key"][:12])
        out.append(new)
    return out, report


def _strings(node):
    """Every string in a parsed JSON value, keys included."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def scan_file(path, grams: set, n: int = N) -> int:
    """How many passages in a file repeat a question. JSON files are decoded
    first, so that escapes such as \\n or \\u2019 cannot hide a passage."""
    path, text = Path(path), Path(path).read_text()
    if path.suffix == ".jsonl":
        docs = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif path.suffix == ".json":
        docs = [json.loads(text)]
    else:
        return len(runs(text, grams, n))
    return sum(len(runs(t, grams, n)) for doc in docs for t in _strings(doc))


def main():
    from audit_fermi import load_raw

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fermi-dir", required=True)
    ap.add_argument("--cache", default=None, help="raw cache to redact")
    ap.add_argument("--out", default=None, help="where to write the redacted cache")
    ap.add_argument("--check", nargs="*", default=[], help="further files to scan with the same rule (not changed)")
    ap.add_argument("--n", type=int, default=N, help="how many consecutive question words count as a repeat")
    a = ap.parse_args()
    questions = [it["question"] for it in load_raw(a.fermi_dir).values()]
    grams = ngrams_of(questions, a.n)
    result = {"rule": f"no {a.n} or more consecutive words of any of the {len(questions)} dataset questions, "
                      f"and no whole question of {SHORT} to {a.n - 1} words", "clean": True}
    if a.cache:
        if not a.out or Path(a.out).resolve() == Path(a.cache).resolve():
            raise SystemExit("--out is required and must differ from --cache")
        records = [json.loads(line) for line in Path(a.cache).read_text().splitlines() if line.strip()]
        try:
            redacted, report = redact_cache(records, grams, a.n)
        except ValueError as e:
            raise SystemExit(f"stopped, nothing written: {e}")
        result["cache"] = report
        if report["left_over"]:
            result["clean"] = False
            print(json.dumps(result, indent=1))
            raise SystemExit("stopped, nothing written: question words remain where they may not be edited (names or "
                             "formulas); see left_over_keys")
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text("".join(json.dumps(r) + "\n" for r in redacted))
        result["cache"]["written"] = a.out
    result["checked"] = {}
    for path in ([a.out] if a.cache else []) + list(a.check):
        hits = scan_file(path, grams, a.n)
        result["checked"][path] = hits
        result["clean"] = result["clean"] and hits == 0
    print(json.dumps(result, indent=1))
    sys.exit(0 if result["clean"] else 1)


if __name__ == "__main__":
    main()
