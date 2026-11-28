"""Checks for the website backend: persistence, table, sources and QA fixes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.criteria import parse_criteria
from app.documents import Document
from app.findings import Finding, FindingSource, validate_regulations, verify_quotes
from app.main import app
from app import storage

CONTRACT_TEXT = (
    "Договор\n--- page 1 ---\n"
    "п. 3.1 Срок поставки: 10 рабочих дней с даты подписания.\n"
)
SPEC_TEXT = (
    "Техническое задание\n--- page 1 ---\n"
    "п. 2.4 Срок поставки: 10 календарных дней с даты подписания.\n"
)
FOUR_COLUMNS = ("fragment", "what_is_wrong", "why_it_matters", "suggested_fix")


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    monkeypatch.setenv("PRECHECK_DB_PATH", str(tmp_path / "checks.sqlite3"))
    return TestClient(app)


def _create(client: TestClient, files: list[tuple[str, bytes]]) -> dict:
    uploads = [("files", (name, content, "text/plain")) for name, content in files]
    response = client.post("/api/checks", files=uploads)
    assert response.status_code == 200, response.text
    return response.json()


def _package() -> list[tuple[str, bytes]]:
    return [
        ("contract.txt", CONTRACT_TEXT.encode("utf-8")),
        ("spec.txt", SPEC_TEXT.encode("utf-8")),
    ]


def test_result_survives_process_restart(client, tmp_path):
    created = _create(client, _package())
    assert storage.load_check(created["check_id"])["status"] == "completed"

    # Reading again opens a new connection to the same file.
    read = client.get(f"/api/checks/{created['check_id']}")
    assert read.status_code == 200, read.text
    assert read.json() == storage.load_check(created["check_id"])


def test_table_endpoint_returns_four_columns_and_both_quotes(client):
    created = _create(client, _package())
    response = client.get(f"/api/checks/{created['check_id']}/table")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert rows, rows
    row = rows[0]
    for column in FOUR_COLUMNS:
        assert row[column], row
    assert row["kind"] == "contradiction"
    assert {source["file_name"] for source in row["sources"]} == {
        "contract.txt",
        "spec.txt",
    }
    assert all(source["verified"] for source in row["sources"]), row


def test_source_viewer_lists_pages_and_locates_quote(client):
    created = _create(client, _package())
    check_id = created["check_id"]
    response = client.get(f"/api/checks/{check_id}/documents/contract")
    assert response.status_code == 200, response.text
    document = response.json()
    assert document["file_name"] == "contract.txt"
    assert [page["page"] for page in document["pages"]] == [1]

    located = client.get(
        f"/api/checks/{check_id}/documents/contract",
        params={"quote": "10 рабочих дней"},
    )
    assert located.status_code == 200, located.text
    assert located.json()["matches"][0]["page"] == 1
    assert client.get(f"/api/checks/{check_id}/documents/unknown").status_code == 404


def test_same_stem_documents_keep_separate_ids_and_contradiction(client):
    created = _create(
        client,
        [
            ("contract.txt", CONTRACT_TEXT.encode("utf-8")),
            ("contract.md", SPEC_TEXT.encode("utf-8")),
        ],
    )
    result = client.get(f"/api/checks/{created['check_id']}").json()
    assert len(result["documents"]) == 2, result["documents"]
    assert any(f["kind"] == "contradiction" for f in result["findings"]), result


def test_short_quote_is_not_verified():
    document = Document("contract", "contract", ["Срок: 10 и ещё какой-то длинный текст здесь"])
    finding = Finding(
        id="F-01",
        kind="ambiguity",
        fragment="fragment",
        what_is_wrong="what",
        why_it_matters="why",
        suggested_fix="fix",
        sources=[
            FindingSource("contract.txt", "contract", "contract", 1, "10", "п. 1")
        ],
    )
    assert verify_quotes([finding], [document]) == []


def test_unverified_regulation_is_removed_with_warning():
    finding = Finding(
        id="F-01",
        kind="normative",
        fragment="fragment",
        what_is_wrong="what",
        why_it_matters="why",
        suggested_fix="fix",
        regulation={"code": "44-ФЗ", "clause": "п. 99 выдуманного регламента"},
    )
    cleaned, warnings = validate_regulations([finding], {"entries": []})
    assert cleaned[0].regulation is None
    assert warnings and "not verified" in warnings[0]


def test_working_days_and_stages_are_extracted():
    raw = {
        "criteria_set_id": "gis-demo",
        "version": "1.0",
        "case": "synthetic",
        "units": ["day", "count"],
        "criteria": [
            {
                "id": "X-01",
                "title": "Срок этапа",
                "unit": "day",
                "evidence": [
                    {"role": "term", "document_types": ["contract"], "required": True}
                ],
            },
            {
                "id": "X-02",
                "title": "Число этапов",
                "unit": "count",
                "evidence": [
                    {"role": "stages", "document_types": ["other"], "required": True}
                ],
            },
        ],
    }
    criteria = parse_criteria(raw)
    documents = [
        Document("contract", "contract", ["Срок поставки: 10 рабочих дней."]),
        Document("spec", "other", ["Всего 3 этапа."]),
    ]
    from app.extraction import extract_facts

    assert [f.value for f in extract_facts(criteria.criteria[0], documents)["term"]] == [10.0]
    assert [f.value for f in extract_facts(criteria.criteria[1], documents)["stages"]] == [3.0]


def test_verified_quote_can_resolve_upload_name_when_model_used_page_heading():
    from dataclasses import replace
    from app.models import Document

    doc = Document(document_id="contract", document_type="contract", pages=["Цена включает налог."])
    source = FindingSource(file_name="contract", document_id="Заголовок", document_type="contract", page=1, quote="Цена включает налог.")
    finding = Finding(id="F-1", kind="ambiguity", fragment="", what_is_wrong="", why_it_matters="", suggested_fix="", sources=[source])
    resolved = verify_quotes([finding], [doc], {"contract": "contract.pdf"})
    assert resolved[0].sources[0].document_id == "contract"
    assert resolved[0].sources[0].file_name == "contract.pdf"
    finding.sources = [replace(source, quote="Другая формулировка.")]
    assert verify_quotes([finding], [doc], {"contract": "contract.pdf"}) == []
