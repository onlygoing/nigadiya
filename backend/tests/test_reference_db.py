"""Tests for the SQLite reference database used by exact document comparison."""

from __future__ import annotations

from pathlib import Path

import pytest

from app import reference_db
from app.checks import DISCLAIMER, create_check
from app.criteria import load_criteria, parse_criteria
from app.documents import load_documents

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "data" / "examples"
DEMO_SET = EXAMPLES / "DEMO-SET-01"


@pytest.fixture(autouse=True)
def reference_db_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("PRECHECK_REFERENCE_DB_PATH", str(tmp_path / "reference.sqlite3"))


def test_seed_is_idempotent():
    first = reference_db.seed()
    second = reference_db.seed()
    assert first == second == 7
    assert len(reference_db.list_profiles()) == 2
    profile = reference_db.get_profile("criteria-demo-01")
    assert profile is not None
    assert len(profile["checks"]) == 5


def test_unknown_profile_returns_none():
    reference_db.seed()
    assert reference_db.get_profile("no-such-criteria-set") is None


def test_exact_comparison_keeps_sources_and_conflicts():
    reference_db.seed()
    criteria_set = load_criteria(EXAMPLES / "criteria-demo-01.json")
    documents = load_documents(DEMO_SET)
    profile = reference_db.get_profile("criteria-demo-01")

    result = reference_db.compare(criteria_set, documents, profile)

    by_key = {(item["criterion_id"], item["role"]): item for item in result["checks"]}
    amount = by_key[("C-01", "amount")]
    assert amount["status"] == "conflict"
    assert amount["observed_values"] == [1_480_000.0, 1_500_000.0]

    quantity = by_key[("C-02", "act_quantity")]
    assert quantity["status"] == "match"
    assert quantity["observed"] == 940.0
    assert quantity["sources"]
    assert "940 шт" in quantity["sources"][0]["fragment"]
    assert quantity["sources"][0]["page"] == 1

    assert by_key[("C-03", "delivery_term")]["status"] == "match"
    assert by_key[("C-05", "confirmed_lines")]["observed"] == 19.0
    assert by_key[("C-05", "total_lines")]["observed"] == 20.0
    assert result["status"] == "conflict"


def test_missing_facts_are_not_invented():
    reference_db.seed()
    criteria_set = load_criteria(EXAMPLES / "criteria-demo-01.json")
    profile = reference_db.get_profile("criteria-demo-01")

    result = reference_db.compare(criteria_set, [], profile)

    assert all(item["status"] == "missing" for item in result["checks"])
    assert all(item["observed"] is None for item in result["checks"])
    assert all(item["sources"] == [] for item in result["checks"])


def test_compare_check_uses_reference_from_json(tmp_path):
    reference_db.seed()
    criteria = parse_criteria(
        {
            "criteria_set_id": "criteria-demo-01",
            "version": "1.0",
            "case": "test",
            "units": ["RUB", "pcs", "day", "count", "ratio"],
            "criteria": [
                {
                    "id": "C-01",
                    "title": "amount",
                    "unit": "RUB",
                    "evidence": [{"role": "amount", "document_types": ["contract"]}],
                }
            ],
        }
    )
    documents = load_documents(DEMO_SET)
    result = reference_db.compare(criteria, documents, reference_db.get_profile("criteria-demo-01"))
    assert result["checks"][0]["status"] == "conflict"


def test_unknown_criteria_derives_reference_from_rules():
    criteria = {
        "criteria_set_id": "custom-derived-01",
        "version": "1.0",
        "case": "custom",
        "units": ["RUB"],
        "criteria": [
            {
                "id": "X-01",
                "title": "custom amount limit",
                "unit": "RUB",
                "evidence": [{"role": "amount", "document_types": ["contract"]}],
                "rule": {
                    "op": "<=",
                    "threshold": 1500000,
                    "bind": "amount",
                    "expected_unit": "RUB",
                },
            }
        ],
    }

    result = reference_db.compare_check(criteria, load_documents(DEMO_SET))

    assert result is not None
    assert result["source_criteria"] == "derived-from-uploaded-criteria"
    assert result["checks"][0]["expected"] == 1500000.0
    assert result["checks"][0]["status"] == "conflict"


def test_api_result_contains_reference_and_disclaimer():
    reference_db.seed()
    criteria_bytes = (EXAMPLES / "criteria-demo-01.json").read_bytes()
    files = [(path.name, path.read_bytes()) for path in sorted(DEMO_SET.glob("*.txt"))]

    result = create_check(files, criteria_bytes)

    assert result["status"] == "completed"
    assert result["disclaimer"] == DISCLAIMER
    assert result["reference"] is not None
    assert result["reference"]["criteria_set_id"] == "criteria-demo-01"
    assert len(result["reference"]["checks"]) == 5
    assert not any("api_key" in key.lower() for key in result)
