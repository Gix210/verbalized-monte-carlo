"""How the model answered, by kind of call, from the stored replies.

    python scripts/reply_stats.py results/cache_sonnet.jsonl

For each kind of call (point estimate, direct quantiles, decomposition): how
often the model used hidden thinking, how often it wrote working in plain text
before its JSON answer, and how long the replies were. Needs no dataset and
makes no API call. The kind is read off the reply's own JSON keys.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path


def kind(text: str) -> str:
    return ("decomposition" if '"formula"' in text else "direct quantiles" if '"quantiles"' in text
            else "point" if '"estimate"' in text else "no answer")


def stats(cache_path) -> dict:
    recs = [json.loads(line) for line in Path(cache_path).read_text().splitlines() if line.strip()]
    by: dict[str, list] = {}
    for r in recs:
        by.setdefault(kind(r["response"]), []).append(r)
    out = {"replies": len(recs), "second_attempts": sum(1 for r in recs if r["sample_index"] % 100),
           "input_tokens": sum(r["meta"].get("input_tokens") or 0 for r in recs),
           "output_tokens": sum(r["meta"].get("output_tokens") or 0 for r in recs),
           "thinking_tokens": sum(r["meta"].get("thinking_tokens") or 0 for r in recs),
           "replies_with_redacted_passages": sum(1 for r in recs if r["meta"].get("redacted_passages")), "by_kind": {}}
    for k, v in sorted(by.items()):
        think = [r["meta"].get("thinking_tokens") or 0 for r in v]
        lead = [r["response"].find("{") if "{" in r["response"] else len(r["response"]) for r in v]
        out["by_kind"][k] = {"replies": len(v), "share_with_hidden_thinking": round(sum(t > 0 for t in think) / len(v), 3),
                             "share_with_text_before_the_answer": round(sum(c > 20 for c in lead) / len(v), 3),
                             "median_chars_before_the_answer": statistics.median(lead),
                             "mean_output_tokens": round(statistics.mean(r["meta"].get("output_tokens") or 0 for r in v))}
    return out


if __name__ == "__main__":
    print(json.dumps(stats(sys.argv[1]), indent=1))
