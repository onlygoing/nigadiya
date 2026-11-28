"""Whitelist-only arithmetic for formula-as-data. No eval, no attribute access."""

from __future__ import annotations

import ast
from typing import Any

_OPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
}

# Parsed node: ("num", value) | ("name", role) | ("op", fn, left, right) | ("neg", node)
Node = tuple


def parse_expression(expr: str, roles: set[str]) -> Node:
    """Parse an arithmetic expression using a strict whitelist."""
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"invalid formula syntax: {expr!r}") from exc
    return _walk(tree.body, roles)


def _walk(node: ast.AST, roles: set[str]) -> Node:
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return ("op", _OPS[type(node.op)], _walk(node.left, roles), _walk(node.right, roles))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return ("neg", _walk(node.operand, roles))
    if isinstance(node, ast.Name):
        if node.id not in roles:
            raise ValueError(f"unknown role in formula: {node.id}")
        return ("name", node.id)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return ("num", float(node.value))
    raise ValueError(f"disallowed formula element: {ast.dump(node)}")


def evaluate(node: Node, values: dict[str, float]) -> float | None:
    """Return None (unknown) instead of guessing when an input is missing or invalid."""
    kind = node[0]
    if kind == "num":
        return float(node[1])
    if kind == "name":
        return values.get(node[1])
    if kind == "neg":
        inner = evaluate(node[1], values)
        return None if inner is None else -inner
    left = evaluate(node[2], values)
    right = evaluate(node[3], values)
    if left is None or right is None:
        return None
    try:
        return float(node[1](left, right))
    except (ZeroDivisionError, OverflowError):
        return None


def apply_compare(value: float | None, compare: dict[str, Any] | None) -> str:
    if value is None or not compare:
        return "unknown"
    op = compare["op"]
    threshold = float(compare["threshold"])
    checks = {
        ">=": lambda: value >= threshold,
        "<=": lambda: value <= threshold,
        ">": lambda: value > threshold,
        "<": lambda: value < threshold,
        "==": lambda: value == threshold,
        "!=": lambda: value != threshold,
    }
    if op not in checks:
        raise ValueError(f"unsupported comparison operator: {op}")
    return "pass" if checks[op]() else "fail"


def validate_expression(expr: str, roles: set[str]) -> Node:
    return parse_expression(expr, roles)


def role_names(expr: str) -> set[str]:
    tree = ast.parse(expr.strip(), mode="eval")
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
