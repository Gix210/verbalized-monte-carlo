"""Command line: `vmc ask` for one question, `vmc run-model` for a hand-written model."""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np

from .backends import make_backend
from .elicit import decomposed, direct_quantiles
from .engine import sensitivity, simulate
from .model import VMCModel


def _fmt(x: float) -> str:
    return f"{x:.3g}"


def _print_model(model: VMCModel, res, sens):
    print(f"formula: {model.formula}")
    for v in model.variables:
        q = ", ".join(f"{int(p*100)}%={_fmt(x)}" for p, x in zip(v.dist.probs, v.dist.values))
        extra = f"  [{'; '.join(v.repairs)}]" if v.repairs else ""
        print(f"  {v.name} ({v.unit}): {q}  fit={v.dist.method}{extra}")
    for w in model.warnings:
        print(f"  warning: {w}")
    s = res.summary()
    print("output quantiles:", ", ".join(f"{float(p)*100:.0f}%={_fmt(x)}" for p, x in s["quantiles"].items()))
    print(f"draws={s['n']} dropped={s['dropped']} MC s.e. of log10(median)={s['median_se_log10']:.4f} "
          f"dependence={s['dependence']}{' (correlation matrix repaired)' if s['correlation_repaired'] else ''}")
    print("sensitivity (share of rank-variance, then Spearman):")
    for k, r in sens.items():
        print(f"  {k}: {r['share']:.2f}  ({r['spearman']:+.2f})")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="vmc")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="decompose and simulate one question with an LLM")
    a.add_argument("question")
    a.add_argument("--unit", default="")
    a.add_argument("--backend", default="anthropic:claude-sonnet-5-5")
    a.add_argument("--cache", default=".vmc_cache.jsonl")
    a.add_argument("--compare-direct", action="store_true")
    r = sub.add_parser("run-model", help="simulate a model JSON file (no LLM)")
    r.add_argument("path")
    r.add_argument("--independent", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "run-model":
        model = VMCModel.from_dict(json.load(open(args.path)))
        res = simulate(model, independent=args.independent)
        _print_model(model, res, sensitivity(res))
        return 0

    be = make_backend(args.backend, args.cache)
    out = decomposed(be, args.question, args.unit)
    if not out["ok"]:
        print("decomposition failed:", out["errors"], file=sys.stderr)
        return 1
    model = VMCModel.from_dict(_model_input(out["model"]), question=args.question, target_unit=args.unit)
    res = simulate(model)
    _print_model(model, res, sensitivity(res))
    if args.compare_direct:
        d = direct_quantiles(be, args.question, args.unit)
        if d["ok"]:
            g = d["grid"]
            print("direct 5/50/95:", _fmt(10 ** g[4]), _fmt(10 ** g[49]), _fmt(10 ** g[94]))
    return 0


def _model_input(m: dict) -> dict:
    """Rebuild the from_dict input from a stored model (keeps repaired values)."""
    names = [v["name"] for v in m["variables"]]
    S = np.array(m["spearman"])
    corr = [{"a": names[i], "b": names[j], "spearman": S[i, j]}
            for i in range(len(names)) for j in range(i + 1, len(names)) if S[i, j] != 0]
    return {"formula": m["formula"], "correlations": corr, "variables": [
        {"name": v["name"], "description": v["description"], "unit": v["unit"],
         "lower_bound": v["dist"]["lower"],
         "quantiles": {str(round(p * 100)): x for p, x in zip(v["dist"]["probs"], v["dist"]["values"])}}
        for v in m["variables"]]}


if __name__ == "__main__":
    sys.exit(main())
