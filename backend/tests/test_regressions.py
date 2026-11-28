"""Regression tests for the defects found in QA review of e506cf1."""

from app.criteria import parse_criteria
from app.documents import Document, split_pages
from app.engine import build_report
from app.extraction import extract_facts, split_fragments


def _criteria(evidence, rule=None, formula=None):
    raw = {
        "criteria_set_id": "regression",
        "version": "1.0",
        "case": "regression",
        "units": ["RUB", "pcs", "day", "count", "ratio"],
        "criteria": [
            {
                "id": "R-01",
                "title": "Regression criterion",
                "unit": "count",
                "evidence": evidence,
            }
        ],
    }
    if rule:
        raw["criteria"][0]["rule"] = rule
    if formula:
        raw["criteria"][0]["formula"] = formula
    return parse_criteria(raw)


def test_criterion_without_required_roles_is_not_confirmed_on_empty_package():
    criteria = _criteria([{"role": "confirmation", "document_types": ["act"]}])
    report = build_report(criteria, [])
    assert report.rows[0].status == "missing"
    assert report.gaps


def test_min_count_counts_independent_sources_not_repeats():
    criteria = _criteria(
        [{"role": "confirmation", "document_types": ["act"], "required": True, "min_count": 3}]
    )
    documents = [
        Document(
            document_id="act",
            document_type="act",
            pages=["1 подтверждение, 2 подтверждение, 3 подтверждение"],
        )
    ]
    report = build_report(criteria, documents)
    row = report.rows[0]
    assert row.status == "partial"
    assert any(gap.kind == "insufficient_evidence" for gap in report.gaps)


def test_min_count_is_satisfied_by_three_distinct_fragments():
    criteria = _criteria(
        [{"role": "confirmation", "document_types": ["act"], "required": True, "min_count": 3}]
    )
    documents = [
        Document(
            document_id="act",
            document_type="act",
            pages=["1 подтверждение; 2 подтверждение; 3 подтверждение"],
        )
    ]
    report = build_report(criteria, documents)
    assert report.rows[0].status == "confirmed"


def test_page_markers_keep_declared_numbers():
    pages = split_pages("--- page 3 ---\nC")
    assert pages == ["", "", "C"]
    assert split_pages("Header\n--- page 2 ---\nB") == ["Header", "B"]


def test_fact_from_declared_page_uses_that_page_number():
    criteria = _criteria(
        [{"role": "confirmation", "document_types": ["act"], "required": True}]
    )
    documents = [Document("act", "act", split_pages("--- page 3 ---\n1 подтверждение"))]
    facts = extract_facts(criteria.criteria[0], documents)["confirmation"]
    assert [fact.source.page for fact in facts] == [3]


def test_rule_with_several_values_is_unknown():
    criteria = _criteria(
        [{"role": "confirmation", "document_types": ["act"], "required": True, "min_count": 3}],
        rule={"op": ">=", "threshold": 3, "expected_unit": "count", "bind": "confirmation"},
    )
    documents = [Document("act", "act", ["2 подтверждение; 1 подтверждение"])]
    report = build_report(criteria, documents)
    assert report.rows[0].rule_result == "unknown"


def test_formula_unknown_input_has_reason_and_sources_keep_fragments():
    criteria = _criteria(
        [
            {
                "role": "confirmed_lines",
                "document_types": ["act"],
                "required": True,
                "unit": "count",
                "keywords": ["подтверждено"],
            },
            {
                "role": "total_lines",
                "document_types": ["act"],
                "required": True,
                "unit": "count",
                "keywords": ["всего"],
            },
        ],
        formula={
            "expr": "confirmed_lines / total_lines",
            "expected_unit": "ratio",
            "compare": {"op": ">=", "threshold": 0.95},
        },
    )
    documents = [Document("act", "act", ["Подтверждено 19 позиций. Всего 20 позиций."])]
    report = build_report(criteria, documents)
    calc = report.calculations[0]
    assert calc.unknown_inputs == {}
    assert calc.source_fragments
    assert calc.value == 0.95

    partial = build_report(criteria, [Document("act", "act", ["Всего 20 позиций."])])
    calc = partial.calculations[0]
    assert calc.unknown_inputs == {"confirmed_lines": "no fact with a source reference"}
    assert calc.value is None


def test_decimal_ratio_and_amount_without_kopecks_are_extracted():
    assert split_fragments("Доля 0.95 от объёма") == ["Доля 0.95 от объёма"]

    criteria = _criteria(
        [{"role": "amount", "document_types": ["contract"], "required": True, "unit": "RUB"}]
    )
    facts = extract_facts(
        criteria.criteria[0],
        [Document("contract", "contract", ["Сумма 1 500 000 руб. без копеек"])],
    )["amount"]
    assert [fact.value for fact in facts] == [1500000.0]


def test_ratio_formula_with_different_units_is_rejected():
    try:
        _criteria(
            [
                {"role": "confirmed", "document_types": ["act"], "required": True, "unit": "pcs"},
                {"role": "total", "document_types": ["act"], "required": True, "unit": "RUB"},
            ],
            formula={
                "expr": "confirmed / total",
                "expected_unit": "ratio",
                "compare": {"op": ">=", "threshold": 0.95},
            },
        )
    except ValueError as exc:
        assert "different units" in str(exc)
    else:
        raise AssertionError("ratio formula with different units must be rejected")


def test_health_endpoint_works_without_upload_dependency():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
