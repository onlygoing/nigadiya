import pytest

from app.formula import apply_compare, evaluate, parse_expression, role_names, validate_expression


def test_safe_arithmetic():
    node = parse_expression("a + b * 2", {"a", "b"})
    assert evaluate(node, {"a": 1, "b": 3}) == 7


def test_missing_input_is_unknown_not_zero():
    node = parse_expression("a / b", {"a", "b"})
    assert evaluate(node, {"a": 4}) is None
    assert evaluate(node, {"a": 4, "b": 0}) is None


def test_unknown_role_rejected():
    with pytest.raises(ValueError):
        parse_expression("a + secret", {"a"})


def test_code_injection_rejected():
    with pytest.raises(ValueError):
        parse_expression("__import__('os').system('echo hi')", {"a"})


def test_validate_and_role_names():
    validate_expression("(a - b) / c", {"a", "b", "c"})
    assert role_names("(a - b) / c") == {"a", "b", "c"}


def test_compare_operators():
    assert apply_compare(30, {"op": "<=", "threshold": 30}) == "pass"
    assert apply_compare(31, {"op": "<=", "threshold": 30}) == "fail"
    assert apply_compare(None, {"op": ">=", "threshold": 1}) == "unknown"
