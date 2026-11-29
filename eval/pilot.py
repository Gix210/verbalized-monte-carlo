"""Pilot: run the full pipeline on a few questions that are NOT in the dataset.

    python eval/pilot.py --backend anthropic:claude-sonnet-5-5 --cache results/pilot_cache.jsonl

Purpose: check the API plumbing and measure real token use before the paid
run, without producing a forecast for any evaluation item. Nothing here is
scored against an answer. It prints the projected cost of the full run from
the measured tokens per item, at the standard price and at the batch price.

`--only 0` runs the first question alone. The other questions can then go
through the batch route (`eval/batch.py submit --pilot`), which checks that
route with the same 39 calls. `--backend replay` prints the report for what
is in the cache and cannot call the API.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from run_eval import FROZEN, METHODS, forecast_item  # noqa: E402
from vmc.backends import make_backend  # noqa: E402

# Written for the pilot; none of these is a dataset item.
QUESTIONS = [
    ("How many litres of coffee are drunk in Montreal per day?", "L"),
    ("What is the total mass of the bananas eaten in Canada in one year?", "kg"),
    ("How many heartbeats does a blue whale have in its lifetime?", ""),
]
CALLS_PER_ITEM = 13  # point 1, direct quantiles 1 + 5, decomposition 1 + 5
BATCH_PRICE = 0.5    # the Message Batches API bills every token at half the standard price


def pilot_items(only: list[int] | None = None) -> list[dict]:
    idx = range(len(QUESTIONS)) if only is None else only
    return [{"id": f"pilot:{i}", "split": "pilot", "question": QUESTIONS[i][0], "unit": QUESTIONS[i][1],
             "y": 1.0, "n_facts": -1} for i in idx]


class Tally:
    """Passes calls through and keeps the record of every reply that was used,
    whether it came from the API just now or from the cache."""

    def __init__(self, be):
        self.be, self.name = be, be.name
        self.metas: list[dict] = []

    def complete(self, system, prompt, temperature, sample_index=0):
        out = self.be.complete(system, prompt, temperature, sample_index)
        self.metas.append(self.be.meta_of(self.be.key(system, prompt, temperature, sample_index)))
        return out


def _count(values) -> dict:
    out: dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return out


def summarize(metas: list[dict], n_questions: int, n_items: int, price_in: float, price_out: float) -> dict:
    """Tokens and cost of the pilot calls, and the projection to the full run.
    The projection scales the pilot's cost per question, so it already
    includes repeat calls at the rate the pilot saw them."""
    tok = lambda m, k: m.get(k) or 0
    list_price = lambda m: tok(m, "input_tokens") / 1e6 * price_in + tok(m, "output_tokens") / 1e6 * price_out
    paid = sum(list_price(m) * (BATCH_PRICE if m.get("via") == "batch" else 1.0) for m in metas)
    per_item = sum(map(list_price, metas)) / n_questions
    secs = sorted(m["seconds"] for m in metas if "seconds" in m)
    out = {"questions": n_questions, "calls": len(metas), "calls_per_question": round(len(metas) / n_questions, 2),
           "stop_reasons": _count(m.get("stop_reason") for m in metas),
           "served_models": _count(m.get("served_model") for m in metas),
           "routes": _count(m.get("via", "standard") for m in metas),
           "input_tokens": sum(tok(m, "input_tokens") for m in metas),
           "output_tokens": sum(tok(m, "output_tokens") for m in metas),
           "pilot_cost_usd": round(paid, 3),
           "full_run": {"items": n_items, "calls_without_repeats": n_items * CALLS_PER_ITEM,
                        "projected_calls": round(len(metas) / n_questions * n_items),
                        "projected_cost_usd_standard": round(per_item * n_items, 2),
                        "projected_cost_usd_batch": round(per_item * n_items * BATCH_PRICE, 2)}}
    if any("thinking_tokens" in m for m in metas):
        out["thinking_tokens"] = sum(tok(m, "thinking_tokens") for m in metas)
    if secs:
        out["seconds_per_call"] = {"median": statistics.median(secs), "max": secs[-1]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--only", default=None, help="comma-separated question numbers, e.g. 0 or 1,2 (default: all)")
    ap.add_argument("--price-in", type=float, default=2.0, help="USD per million input tokens")
    ap.add_argument("--price-out", type=float, default=10.0, help="USD per million output tokens (includes thinking)")
    a = ap.parse_args()
    be = Tally(make_backend(a.backend, a.cache))
    items = pilot_items([int(x) for x in a.only.split(",")] if a.only else None)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=len(items)) as ex:  # the questions side by side; calls within one stay in order
        rows = list(ex.map(lambda it: forecast_item(it, be, a.k), items))
    print(f"wall-clock time: {time.time() - t0:.0f} s")
    for item, row in zip(items, rows):
        f = row["forecasts"]
        print(item["id"], {m: ("ok" if f[m]["ok"] else "FAILED " + "; ".join(f[m].get("errors", []))[:90]) for m in METHODS})
        if f["vmc"]["ok"]:
            print("   formula:", f["vmc"]["model"]["formula"], "| inputs:", len(f["vmc"]["model"]["variables"]),
                  "| median:", f"{f['vmc']['point']:.3g}", "| direct median:", f"{f['dq'].get('point', float('nan')):.3g}")
    meta = json.loads(FROZEN.read_text())["meta"]
    print(json.dumps(summarize(be.metas, len(items), meta["n_calibration"] + meta["n_test"], a.price_in, a.price_out), indent=1))


if __name__ == "__main__":
    main()
