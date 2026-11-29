"""Pilot: run the full pipeline on a few questions that are NOT in the dataset.

    python eval/pilot.py --backend anthropic:claude-sonnet-5-5 --cache results/pilot_cache.jsonl

Purpose: check the API plumbing and measure real token use before the paid
run, without producing a forecast for any evaluation item. Nothing here is
scored against an answer. It prints the projected cost of the full run from
the measured tokens per item.
"""
from __future__ import annotations

import argparse
import json
import sys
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--price-in", type=float, default=2.0, help="USD per million input tokens")
    ap.add_argument("--price-out", type=float, default=10.0, help="USD per million output tokens (includes thinking)")
    a = ap.parse_args()
    be = make_backend(a.backend, a.cache)
    rows = []
    for i, (q, u) in enumerate(QUESTIONS):
        item = {"id": f"pilot:{i}", "split": "pilot", "question": q, "unit": u, "y": 1.0, "n_facts": -1}
        rows.append(forecast_item(item, be, a.k))
        f = rows[-1]["forecasts"]
        print(f"pilot:{i}", {m: ("ok" if f[m]["ok"] else "FAILED " + "; ".join(f[m].get("errors", []))[:90]) for m in METHODS})
        if f["vmc"]["ok"]:
            print("   formula:", f["vmc"]["model"]["formula"], "| inputs:", len(f["vmc"]["model"]["variables"]),
                  "| median:", f"{f['vmc']['point']:.3g}", "| direct median:", f"{f['dq'].get('point', float('nan')):.3g}")
    use = be.usage()
    n_items = json.loads(FROZEN.read_text())["meta"]
    n_items = n_items["n_calibration"] + n_items["n_test"]
    cost = lambda tin, tout: tin / 1e6 * a.price_in + tout / 1e6 * a.price_out
    per_in, per_out = use["input_tokens"] / len(QUESTIONS), use["output_tokens"] / len(QUESTIONS)
    print(json.dumps({"calls": use["calls"], "calls_per_item": use["calls"] / len(QUESTIONS), "stop_reasons": use["stop_reasons"],
                      "served_models": be.served_models(), "input_tokens": use["input_tokens"],
                      "output_tokens": use["output_tokens"], "pilot_cost_usd": round(cost(use["input_tokens"], use["output_tokens"]), 3),
                      "full_run": {"items": n_items, "calls_without_retries": n_items * CALLS_PER_ITEM,
                                   "projected_cost_usd": round(cost(per_in * n_items, per_out * n_items), 2)}}, indent=1))


if __name__ == "__main__":
    main()
