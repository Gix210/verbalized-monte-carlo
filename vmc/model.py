"""The decomposition an LLM produces, validated into typed objects."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from . import formula as F
from .quantiles import STANDARD_PROBS, ElicitationError, QuantileDist, parse_quantile_dict, repair_quantiles

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass
class Variable:
    name: str
    description: str
    unit: str
    dist: QuantileDist
    repairs: list[str] = field(default_factory=list)


@dataclass
class VMCModel:
    question: str
    target_unit: str
    variables: list[Variable]
    formula: str
    spearman: np.ndarray  # (d, d)
    tree: object = None
    warnings: list[str] = field(default_factory=list)

    @property
    def names(self) -> list[str]:
        return [v.name for v in self.variables]

    @classmethod
    def from_dict(cls, d: dict, question: str = "", target_unit: str = "", repair: bool = True,
                  fit_method: str = "metalog", require_standard: bool = False) -> "VMCModel":
        """`require_standard` insists on exactly the 5/25/50/75/95 quantiles for
        every input (the eval uses it); hand-written models may use other levels."""
        warnings: list[str] = []
        if not isinstance(d, dict):
            raise ElicitationError("model must be a JSON object")
        raw_vars = d.get("variables") or []
        if not isinstance(raw_vars, list) or not raw_vars:
            raise ElicitationError("no variables")
        variables, seen = [], set()
        for rv in raw_vars:
            if not isinstance(rv, dict):
                raise ElicitationError("each variable must be a JSON object")
            name = str(rv.get("name", "")).strip()
            if not _NAME.match(name) or name in seen:
                raise ElicitationError(f"bad or duplicate variable name {name!r}")
            if name in F.FUNCTION_NAMES:
                raise ElicitationError(f"variable name {name!r} is also a function name")
            seen.add(name)
            probs, vals = parse_quantile_dict(rv.get("quantiles"), require_standard=require_standard)
            # An omitted bound means 0, as the prompt states. If the quantiles then
            # reach 0 or below, the fit rejects the reply (see repair_quantiles).
            lower = rv.get("lower_bound", 0.0)
            try:
                lower = None if lower is None else float(lower)
            except (TypeError, ValueError):
                raise ElicitationError(f"non-numeric lower_bound for {name!r}") from None
            if lower is not None and not np.isfinite(lower):
                raise ElicitationError(f"non-finite lower_bound for {name!r}")
            repairs: list[str] = []
            if repair:
                probs, vals, repairs = repair_quantiles(probs, vals, lower)
            dist = QuantileDist(probs, vals, lower=lower, method=fit_method)
            variables.append(Variable(name, str(rv.get("description", "")), str(rv.get("unit", "")),
                                      dist, repairs + dist.notes))
        names = [v.name for v in variables]
        idx = {n: i for i, n in enumerate(names)}
        S = np.eye(len(names))
        corr = d.get("correlations") or []
        for c in corr if isinstance(corr, list) else []:
            # A malformed entry is treated like an omitted one (independence for
            # that pair) and recorded; it does not void the whole forecast.
            if not isinstance(c, dict):
                warnings.append("ignored malformed correlation entry")
                continue
            a, b = c.get("a"), c.get("b")
            try:
                rho = float(c.get("spearman", 0.0))
            except (TypeError, ValueError):
                rho = float("nan")
            if not np.isfinite(rho):
                warnings.append(f"ignored correlation {a}-{b}: not a number")
                continue
            if a not in idx or b not in idx or a == b:
                warnings.append(f"ignored correlation {a}-{b}")
                continue
            rho = float(np.clip(rho, -0.99, 0.99))
            S[idx[a], idx[b]] = S[idx[b], idx[a]] = rho
        formula = str(d.get("formula", "")).strip()
        tree = F.parse(formula, set(names))
        if getattr(tree, "unused", None):
            warnings.append(f"variables unused by formula: {tree.unused}")
        return cls(question or d.get("question", ""), target_unit or d.get("target_unit", ""),
                   variables, formula, S, tree, warnings)

    def to_dict(self) -> dict:
        return {
            "question": self.question, "target_unit": self.target_unit, "formula": self.formula,
            "variables": [{"name": v.name, "description": v.description, "unit": v.unit,
                           "dist": v.dist.to_dict(), "repairs": v.repairs} for v in self.variables],
            "spearman": self.spearman.tolist(), "warnings": self.warnings,
        }
