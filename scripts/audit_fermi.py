"""Audit the raw allenai/fermi realFP labels (stage 1: arithmetic and units).

For every item, recompute the annotated program with units (pint) and compare
the result to the stated answer. Items whose stated answer disagrees with its
own program by more than a factor of 10, or whose program cannot be compiled,
are flagged. The output is a list of item ids, flags, the frozen split
assignment and a hash of the question text (so that repeated questions can be
found without storing the text). Question text is not redistributed; it is
re-read from the raw JSON at eval time.

This stage cannot see wrong facts. Stage 2 (data/label_audit_stage2.json,
docs/LABEL_AUDIT.md) reads every item for that, and scripts/freeze_items.py
combines both stages into the frozen item list.

Usage:
    git clone --depth 1 https://github.com/allenai/fermi.git /path/to/fermi
    python scripts/audit_fermi.py /path/to/fermi data/fermi_audit.json
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

import pint

UREG = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
UREG.define("USD = [currency]")
# The dataset ships its own unit aliases (units.txt). Without them "people"
# and "person", or "gm" and "gram", look like different units and three
# correct items are rejected as unit mismatches.
for _d in ("person = [person] = _ = people", "sheet = [sheet] = _ = sheets", "gm = gram", "Newton = newton"):
    UREG.define(_d)
OPS = {"Mul", "Div", "Add", "Sub", "Pow", "Log"}
_NUMBER = r"([-+]?[\d.,]*\d(?:[eE][-+]?\d+)?)"


def _normalize(text: str) -> str:
    text = text.strip().replace("^", "**").rstrip(".")
    if text.startswith("$"):
        text = text[1:].strip()
        m = re.match(rf"^{_NUMBER}\s*(.*)$", text)
        text = f"{m.group(1)} USD {m.group(2)}".strip() if m else text + " USD"
    frac = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*(.*)$", text)
    if frac:
        text = f"{int(frac.group(1)) / int(frac.group(2))} {frac.group(3)}"
    return text


def split_answer(text: str) -> tuple[float, str]:
    """'1.3e+9 km**3' -> (1.3e9, 'km**3'); '$52' -> (52.0, 'USD'); '58.5g' -> (58.5, 'g')."""
    m = re.match(rf"^\s*{_NUMBER}\s*(.*)$", _normalize(text))
    if not m:
        raise ValueError(f"no number in {text!r}")
    return float(m.group(1).replace(",", "")), m.group(2).strip()


def _quantity(text: str):
    """Parse '1.3e+9 km**3' into a pint Quantity. Unknown unit words become
    their own base dimension so that 'golf_balls' still cancel."""
    num, unit = split_answer(text)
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


def question_hash(question: str) -> str:
    """Hash of the question with case, punctuation and spacing removed."""
    norm = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", question.lower())).strip()
    return hashlib.sha256(norm.encode()).hexdigest()[:12]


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
        if op != "Log" and len(args) != 2:
            raise ValueError(f"{op} with {len(args)} arguments")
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
            return UREG.Quantity(math.log(*[float(a.to("dimensionless").magnitude) for a in args]), "dimensionless")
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


def _to_stated_units(res, stated):
    """Convert the program result to the stated answer's units. Many dollar
    answers come from facts written as bare numbers, so a result that differs
    from the stated units only by the currency dimension is accepted."""
    try:
        return res.to(stated.units), None
    except pint.errors.DimensionalityError as first:
        try:
            return (res * UREG.Quantity(1, "USD")).to(stated.units), "currency missing in program facts"
        except pint.errors.DimensionalityError:
            raise first from None


def audit_item(item: dict) -> dict:
    n_facts = len(re.findall(r"=A\d+:", item["program"]))
    out = {"status": None, "log10_ratio": None, "unit": "", "n_facts": n_facts,
           "kind": "lookup" if n_facts <= 1 else "decomposable", "qhash": question_hash(item["question"])}
    try:
        out["unit"] = split_answer(item["answer"])[1]
        stated = _quantity(item["answer"])
    except Exception as e:
        out.update(status="answer_unparseable", error=str(e)[:120])
        return out
    try:
        res, note = _to_stated_units(compile_program(item["program"]), stated)
        if note:
            out["unit_note"] = note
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


def load_raw(fermi_dir: str) -> dict[str, dict]:
    """Raw items keyed by '<split>:<index>'."""
    root = Path(fermi_dir) / "data" / "realFP"
    raw = {}
    for split in ("train", "val", "test"):
        for i, item in enumerate(json.loads((root / f"{split}_realfp.json").read_text())):
            raw[f"{split}:{i}"] = item
    return raw


def main(fermi_dir: str, out_path: str) -> None:
    rows = []
    for key, item in load_raw(fermi_dir).items():
        split = key.split(":")[0]
        a = audit_item(item)
        # Frozen assignment: official train+val -> calibration, official test -> test.
        frozen = "calibration" if split in ("train", "val") else "test"
        rows.append({"id": key, "source_split": split, "frozen_split": frozen, **a})
    Path(out_path).write_text(json.dumps(rows, indent=1))
    from collections import Counter

    c = Counter((r["frozen_split"], r["status"], r["kind"]) for r in rows)
    for k in sorted(c):
        print(k, c[k])
    ok = [r for r in rows if r["status"] == "consistent" and r["kind"] == "decomposable"]
    print("consistent and decomposable:", len(ok), "| distinct questions among them:", len({r["qhash"] for r in ok}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
