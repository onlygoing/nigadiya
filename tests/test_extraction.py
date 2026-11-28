from app.criteria import load_criteria
from app.documents import load_documents
from app.extraction import extract_facts, normalize_number

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = ROOT / "data" / "examples" / "criteria-demo-01.json"
PACKAGE = ROOT / "data" / "examples" / "DEMO-SET-01"


def test_every_fact_has_source():
    criteria = load_criteria(CRITERIA)
    docs = load_documents(PACKAGE)
    for criterion in criteria.criteria:
        for facts in extract_facts(criterion, docs).values():
            for fact in facts:
                assert fact.source.document_id
                assert fact.source.page >= 1
                assert fact.source.fragment


def test_contract_amounts_from_two_pages():
    criteria = load_criteria(CRITERIA)
    docs = load_documents(PACKAGE)
    facts = extract_facts(criteria.criteria[0], docs)["amount"]
    values = sorted(fact.value for fact in facts)
    assert values == [1480000.0, 1500000.0]
    assert {fact.source.page for fact in facts} == {1, 2}


def test_no_fact_for_unknown_unit():
    criteria = load_criteria(CRITERIA)
    docs = load_documents(PACKAGE)
    facts = extract_facts(criteria.criteria[0], docs)
    assert all(fact.unit == "RUB" for role_facts in facts.values() for fact in role_facts)


def test_number_normalization():
    assert normalize_number("1 480 000,00") == 1480000.0
    assert normalize_number("0,95") == 0.95
    assert normalize_number("n/a") is None


def test_empty_pages_keep_numbering():
    from app.documents import split_pages

    pages = split_pages("--- page 1 ---\nA\n--- page 2 ---\n\n--- page 3 ---\nC")
    assert pages == ["A", "", "C"]
