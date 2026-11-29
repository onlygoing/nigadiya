"""Regression tests for the defects found in QA review of e506cf1."""

from app.criteria import parse_criteria
from app.documents import Document, split_pages
from app.engine import build_report
from app.extraction import extract_facts, split_fragments
from app.findings import Finding, FindingSource, verify_quotes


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


def _finding(document_id: str, file_name: str, quote: str) -> Finding:
    return Finding(
        id="F-MODEL",
        kind="ambiguity",
        fragment=quote,
        what_is_wrong="Условие требует уточнения.",
        why_it_matters="Условие влияет на сроки.",
        suggested_fix="Уточнить условие.",
        sources=[
            FindingSource(
                file_name=file_name,
                document_id=document_id,
                document_type="other",
                page=1,
                quote=quote,
            )
        ],
    )


def test_model_heading_as_id_and_typed_file_name_still_verify_quote():
    documents = [
        Document("contract", "contract", ["Начальная цена закупки — 435 000 рублей."]),
        Document("spec", "spec", ["Количество — 3 условные единицы."]),
    ]
    file_names = {"contract": "contract.txt", "spec": "spec.txt"}
    quote = "Начальная цена закупки — 435 000 рублей."
    finding = _finding(
        "Выписка по закупке № 0806500000226001017",
        "contract.txt (contract)",
        quote,
    )

    verified = verify_quotes([finding], documents, file_names)

    assert len(verified) == 1
    source = verified[0].sources[0]
    assert source.verified is True
    assert source.document_id == "contract"
    assert source.file_name == "contract.txt"


def test_unique_literal_quote_resolves_document_when_ids_are_invented():
    documents = [
        Document("first", "other", ["Общее введение по закупке."]),
        Document("second", "other", ["Количество — 3 условные единицы."]),
    ]
    file_names = {"first": "1 - Извещение.txt", "second": "2 - Позиция закупки.txt"}
    findings = [
        _finding("Выписка по закупке", "", "Количество — 3 условные единицы."),
        _finding("Выписка по закупке", "", "Такой цитаты нет в документах."),
    ]

    verified = verify_quotes(findings, documents, file_names)

    assert len(verified) == 1
    assert verified[0].sources[0].document_id == "second"
    assert verified[0].sources[0].file_name == "2 - Позиция закупки.txt"
