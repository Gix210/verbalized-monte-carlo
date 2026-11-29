"""Safe, vectorized evaluation of the combining formula an LLM writes.

Only arithmetic, numeric constants, declared variable names and a short list
of functions are allowed. Anything else (attributes, subscripts,
comprehensions, lambdas, imports) is rejected before evaluation.
"""
from __future__ import annotations

import ast
import operator
from functools import reduce

import numpy as np

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow}
_UN = {ast.USub: operator.neg, ast.UAdd: operator.pos}
# Every function has a fixed arity, checked at parse time. numpy ufuncs take an
# optional positional `out` array, so an unchecked "min(a, b, c)" would return
# min(a, b) and overwrite the draws of c, and "log(a, b)" would overwrite b.
_UNARY = {"log": np.log, "log10": np.log10, "exp": np.exp, "sqrt": np.sqrt, "abs": np.abs}
_NARY = {"min": np.minimum, "max": np.maximum}  # two or more arguments, reduced pairwise
FUNCTION_NAMES = frozenset(_UNARY) | frozenset(_NARY)
MAX_NODES = 500  # keeps evaluation depth far below Python's recursion limit


class FormulaError(ValueError):
    pass


def parse(formula: str, variables: set[str]) -> ast.Expression:
    clash = sorted(set(variables) & FUNCTION_NAMES)
    if clash:
        raise FormulaError(f"variable names that are also function names: {clash}")
    try:
        tree = ast.parse(formula.replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
        raise FormulaError(f"syntax error: {e}") from e
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES:
        raise FormulaError(f"formula too long ({len(nodes)} syntax nodes, limit {MAX_NODES})")
    callees = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    used = set()
    for node in nodes:
        if isinstance(node, (ast.Expression, ast.Load)) or type(node) in _BIN or type(node) in _UN:
            continue
        if isinstance(node, (ast.BinOp, ast.UnaryOp)):
            continue  # the operator itself is checked when its own node is visited
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            try:
                finite = np.isfinite(float(node.value))
            except OverflowError:
                finite = False
            if not finite:
                raise FormulaError("numeric constant out of range")
            continue
        if isinstance(node, ast.Name):
            if id(node) in callees:
                if node.id not in FUNCTION_NAMES:
                    raise FormulaError(f"unknown function {node.id!r}; allowed: {sorted(FUNCTION_NAMES)}")
                continue
            if node.id in FUNCTION_NAMES:
                raise FormulaError(f"function {node.id!r} used as a value")
            if node.id not in variables:
                raise FormulaError(f"unknown name {node.id!r}")
            used.add(node.id)
            continue
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.keywords:
                raise FormulaError(f"only plain calls to {sorted(FUNCTION_NAMES)} are allowed")
            name, n = node.func.id, len(node.args)
            if name in _UNARY and n != 1:
                raise FormulaError(f"{name}() takes exactly one argument, got {n}")
            if name in _NARY and n < 2:
                raise FormulaError(f"{name}() needs at least two arguments, got {n}")
            continue
        raise FormulaError(f"disallowed syntax: {type(node).__name__}")
    unused = set(variables) - used
    if unused:
        # Not fatal, but a sign the decomposition and formula disagree.
        tree.unused = sorted(unused)  # type: ignore[attr-defined]
    return tree


def evaluate(tree: ast.Expression, env: dict[str, np.ndarray]) -> np.ndarray:
    """Evaluate a tree returned by `parse`. Inputs in `env` are never modified.
    Overflow and invalid operations give inf or nan (the caller counts them)."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp):
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp):
            return _UN[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Constant):
            return np.float64(n.value)  # numpy scalar: overflow gives inf instead of raising
        if isinstance(n, ast.Name):
            return env[n.id]
        if isinstance(n, ast.Call):
            args = [ev(a) for a in n.args]
            name = n.func.id
            return _UNARY[name](args[0]) if name in _UNARY else reduce(_NARY[name], args)
        raise FormulaError(type(n).__name__)

    try:
        with np.errstate(all="ignore"):
            return np.asarray(ev(tree), dtype=float)
    except FormulaError:
        raise
    except (ArithmeticError, RecursionError, TypeError, ValueError, KeyError) as e:
        raise FormulaError(f"cannot evaluate: {type(e).__name__}: {e}") from e
