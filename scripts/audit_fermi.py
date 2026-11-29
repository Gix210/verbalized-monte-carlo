"""Audit the raw allenai/fermi realFP labels.

For every item, recompute the annotated program with units (pint) and compare
the result to the stated answer. Items whose stated answer disagrees with its
own program by more than a factor of 10, or whose program cannot be compiled,
are flagged. The output is a list of item ids, flags and the frozen split
assignment. Question text is not redistributed; it is re-read from the raw
JSON at eval time.

Usage:
    git clone --depth 1 https://github.com/allenai/fermi.git /path/to/fermi
    python scripts/audit_fermi.py /path/to/fermi data/fermi_audit.json
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import pint

UREG = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
UREG.define("USD = [currency]")
OPS = {"Mul", "Div", "Add", "Sub", "Pow", "Log"}


def _quantity(text: str):
    """Parse '1.3e+9 km**3' into a pint Quantity. Unknown unit words become
    their own base dimension so that 'people' or 'golf_balls' still cancel."""
    text = text.strip().replace("^", "**").rstrip(".")
    if text.startswith("$"):
        text = text[1:].strip() + " USD"
    frac = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*(.*)$", text)
    if frac:
        text = f"{int(frac.group(1)) / int(frac.group(2))} {frac.group(3)}"
    m = re.match(r"^\s*([-+]?[\d.,]*\d(?:[eE][-+]?\d+)?)\s*(.*)$", text)
    if not m:
        raise ValueError(f"no number in {text!r}")
    num = float(m.group(1).replace(",", ""))
    unit = m.group(2).strip()
    if not unit:
        return UREG.Quantity(num, "dimensionless")
    for _ in range(6):
        try:
            return UREG.Quantity(num, unit)
        except pint.errors.UndefinedUnitError as e:
            word = str(e.unit_names[0]) if getattr(e, "unit_names", None) else str(e).split("'")[1]
            safe = re.sub(r"\W", "_", word)
            UREG.define(f"{safe} = [{safe}]")
        except Exception as e:  # syntax problems in the unit string
            raise ValueError(f"bad unit {unit!r}: {e}") from e
    raise ValueError(f"could not resolve unit {unit!r}")


def _split_args(s: str) -> list[str]:
    depth, cur, out = 0, "", []
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return out


def _eval(expr: str, defs: dict[str, str], answers: dict[str, str], depth=0):
    if depth > 40:
        raise RecursionError("program too deep or cyclic")
    expr = expr.strip()
    m = re.match(r"^([A-Za-z]+)\s*\((.*)\)$", expr)
    if m and m.group(1) in OPS:
        op, args = m.group(1), [_eval(a, defs, answers, depth + 1) for a in _split_args(m.group(2))]
        if op == "Mul":
            return args[0] * args[1]
        if op == "Div":
            return args[0] / args[1]
        if op == "Add":
            return args[0] + args[1].to(args[0].units)
        if op == "Sub":
            return args[0] - args[1].to(args[0].units)
        if op == "Pow":
            return args[0] ** float(args[1].to("dimensionless").magnitude)
        if op == "Log":
            return UREG.Quantity(math.log(float(args[0].to("dimensionless").magnitude)), "dimensionless")
    if re.fullmatch(r"Q\d+", expr):
        return _eval(defs[expr], defs, answers, depth + 1)
    if re.fullmatch(r"A\d+", expr):
        return _quantity(answers[expr])
    return _quantity(expr)


def compile_program(program: str):
    parts = [p.strip() for p in program.split("=") if p.strip()]
    answers, defs, final = {}, {}, None
    for p in parts:
        if re.match(r"^A\d+:", p):
            k, v = p.split(":", 1)
            answers[k.strip()] = v.strip()
        elif "->" in p:
            lhs, rhs = p.split("->", 1)
            defs[lhs.strip()] = rhs.split("|")[0].strip()
        elif p.startswith("P:"):
            final = p[2:].split("|")[0].strip()
    if final is None:
        raise ValueError("no P: line")
    return _eval(final, defs, answers)


def audit_item(item: dict) -> dict:
    n_facts = len(re.findall(r"=A\d+:", item["program"]))
    out = {"status": None, "log10_ratio": None, "unit": " ".join(item["answer"].split()[1:]),
           "n_facts": n_facts, "kind": "lookup" if n_facts <= 1 else "decomposable"}
    try:
        stated = _quantity(item["answer"])
    except Exception as e:
        out.update(status="answer_unparseable", error=str(e)[:120])
        return out
    try:
        res = compile_program(item["program"])
        res = res.to(stated.units)
        r, s = float(res.magnitude), float(stated.magnitude)
        if r <= 0 or s <= 0 or not math.isfinite(r):
            out.update(status="nonpositive")
            return out
        lr = math.log10(s / r)
        out["log10_ratio"] = round(lr, 4)
        out["status"] = "consistent" if abs(lr) <= 1 else "inconsistent"
    except Exception as e:
        out.update(status="uncompilable", error=f"{type(e).__name__}: {str(e)[:120]}")
    if out["status"] in (None,):
        out["status"] = "uncompilable"
    try:
        if float(stated.magnitude) <= 0:
            out["status"] = "nonpositive"
    except Exception:
        pass
    return out


def main(fermi_dir: str, out_path: str) -> None:
    root = Path(fermi_dir) / "data" / "realFP"
    rows = []
    for split in ("train", "val", "test"):
        items = json.loads((root / f"{split}_realfp.json").read_text())
        for i, item in enumerate(items):
            a = audit_item(item)
            # Frozen assignment: official train+val -> calibration, official test -> test.
            frozen = "calibration" if split in ("train", "val") else "test"
            rows.append({"id": f"{split}:{i}", "source_split": split, "frozen_split": frozen, **a})
    Path(out_path).write_text(json.dumps(rows, indent=1))
    from collections import Counter

    c = Counter((r["frozen_split"], r["status"], r["kind"]) for r in rows)
    for k in sorted(c):
        print(k, c[k])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
