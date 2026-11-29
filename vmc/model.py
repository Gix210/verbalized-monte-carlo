"""The decomposition an LLM produces, validated into typed objects."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from . import formula as F
from .quantiles import ElicitationError, QuantileDist, repair_quantiles

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
STANDARD_PROBS = (0.05, 0.25, 0.5, 0.75, 0.95)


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
                  fit_method: str = "metalog") -> "VMCModel":
        warnings: list[str] = []
        raw_vars = d.get("variables") or []
        if not raw_vars:
            raise ElicitationError("no variables")
        variables, seen = [], set()
        for rv in raw_vars:
            name = str(rv.get("name", "")).strip()
            if not _NAME.match(name) or name in seen:
                raise ElicitationError(f"bad or duplicate variable name {name!r}")
            seen.add(name)
            q = rv.get("quantiles") or {}
            probs = np.array([float(k) / (100.0 if float(k) > 1 else 1.0) for k in q.keys()])
            vals = np.array([float(v) for v in q.values()])
            lower = rv.get("lower_bound", 0.0)
            lower = None if lower is None else float(lower)
            repairs: list[str] = []
            if repair:
                probs, vals, repairs = repair_quantiles(probs, vals, lower)
            dist = QuantileDist(probs, vals, lower=lower, method=fit_method)
            variables.append(Variable(name, str(rv.get("description", "")), str(rv.get("unit", "")),
                                      dist, repairs + dist.notes))
        names = [v.name for v in variables]
        idx = {n: i for i, n in enumerate(names)}
        S = np.eye(len(names))
        for c in d.get("correlations") or []:
            a, b, rho = c.get("a"), c.get("b"), float(c.get("spearman", 0.0))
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
