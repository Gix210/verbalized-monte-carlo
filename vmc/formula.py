"""Safe, vectorized evaluation of the combining formula an LLM writes.

Only arithmetic, numeric constants, declared variable names and a short list
of numpy functions are allowed. Anything else (attributes, subscripts,
comprehensions, lambdas, imports) is rejected before evaluation.
"""
from __future__ import annotations

import ast
import operator

import numpy as np

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow}
_UN = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"log": np.log, "log10": np.log10, "exp": np.exp, "sqrt": np.sqrt,
          "min": np.minimum, "max": np.maximum, "abs": np.abs}


class FormulaError(ValueError):
    pass


def parse(formula: str, variables: set[str]) -> ast.Expression:
    try:
        tree = ast.parse(formula.replace("^", "**"), mode="eval")
    except SyntaxError as e:
        raise FormulaError(f"syntax error: {e}") from e
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.Load)) or type(node) in _BIN or type(node) in _UN:
            continue
        if isinstance(node, (ast.BinOp, ast.UnaryOp)):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            continue
        if isinstance(node, ast.Name):
            if node.id in _FUNCS:
                continue
            if node.id not in variables:
                raise FormulaError(f"unknown name {node.id!r}")
            used.add(node.id)
            continue
        if isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in _FUNCS) or node.keywords:
                raise FormulaError("only calls to log/log10/exp/sqrt/min/max/abs are allowed")
            continue
        raise FormulaError(f"disallowed syntax: {type(node).__name__}")
    unused = variables - used
    if unused:
        # Not fatal, but a sign the decomposition and formula disagree.
        tree.unused = sorted(unused)  # type: ignore[attr-defined]
    return tree


def evaluate(tree: ast.Expression, env: dict[str, np.ndarray]) -> np.ndarray:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp):
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp):
            return _UN[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.Name):
            return env[n.id]
        if isinstance(n, ast.Call):
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise FormulaError(type(n).__name__)

    with np.errstate(all="ignore"):
        return np.asarray(ev(tree), dtype=float)
