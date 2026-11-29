"""Check that two forecast files hold the same forecasts.

    python scripts/compare_forecasts.py results/forecasts_a.jsonl results/forecasts_b.jsonl

Used after `redact_cache.py`: the forecasts rebuilt from the redacted cache
must equal the ones from the raw run in every number. The first line of each
file (the run record) and the free-text strings that redaction may edit
("description", "reason") are left out of the comparison; everything else
has to match exactly. Prints a short JSON summary; exit code 0 only if the
files agree.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FREE_TEXT_KEYS = ("description", "reason")


def core(node):
    if isinstance(node, dict):
        return {k: core(v) for k, v in node.items() if k not in FREE_TEXT_KEYS}
    return [core(v) for v in node] if isinstance(node, list) else node


def load(path) -> dict[str, dict]:
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    return {r["id"]: core(r) for r in rows if "id" in r}


def compare(a_path, b_path) -> dict:
    a, b = load(a_path), load(b_path)
    differing = sorted(i for i in a.keys() & b.keys() if a[i] != b[i])
    return {"rows_a": len(a), "rows_b": len(b), "only_in_a": len(a.keys() - b.keys()), "only_in_b": len(b.keys() - a.keys()),
            "differing": len(differing), "first_differing_ids": differing[:5],
            "identical": bool(a) and a.keys() == b.keys() and not differing}


if __name__ == "__main__":
    out = compare(sys.argv[1], sys.argv[2])
    print(json.dumps(out, indent=1))
    sys.exit(0 if out["identical"] else 1)
