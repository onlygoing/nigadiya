"""Independent contract checks for the specialist-facing web backend."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]

CONTRACT_TEXT = (
    "Договор поставки\n--- page 1 ---\n"
    "п. 3.1 Срок поставки: 10 рабочих дней с даты подписания.\n"
)
SPEC_TEXT = (
    "Техническое задание\n--- page 1 ---\n"
    "п. 2.4 Срок поставки: 10 календарных дней с даты подписания.\n"
)

FOUR_COLUMNS = ("fragment", "what_is_wrong", "why_it_matters", "suggested_fix")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    return TestClient(app)


def _create(client: TestClient) -> dict:
    files = [
        ("files", ("contract.txt", CONTRACT_TEXT.encode("utf-8"), "text/plain")),
        ("files", ("spec.txt", SPEC_TEXT.encode("utf-8"), "text/plain")),
    ]
    response = client.post("/api/checks", files=files)
    assert response.status_code == 200, response.text
    created = response.json()
    result = client.get(f"/api/checks/{created['check_id']}")
    assert result.status_code == 200, result.text
    return result.json()


def _contradiction(result: dict) -> dict:
    finding = next((f for f in result["findings"] if f["kind"] == "contradiction"), None)
    assert finding is not None, result["findings"]
    return finding


def test_finding_fields_cover_the_four_specialist_columns(client):
    finding = _contradiction(_create(client))
    for column in FOUR_COLUMNS:
        assert finding.get(column), f"empty column {column}"
    sources = finding["sources"]
    assert len(sources) == 2, sources
    assert {source["file_name"] for source in sources} == {"contract.txt", "spec.txt"}
    assert all(source["verified"] for source in sources), sources


def test_no_verdict_language_in_result(client):
    result = _create(client)

    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for item in value.values():
                yield from strings(item)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)

    text = " ".join(strings(result)).casefold()
    assert "соответствует" not in text, result
    assert "неверно" not in text and "ошибка закупки" not in text, result


@pytest.mark.skipif(
    "/api/checks/{check_id}/table" not in {route.path for route in app.routes},
    reason="table endpoint is not implemented on this branch yet",
)
def test_table_endpoint_returns_four_columns_and_both_quotes(client):
    result = _create(client)
    response = client.get(f"/api/checks/{result['check_id']}/table")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert rows, rows
    for row in rows:
        for column in FOUR_COLUMNS:
            assert column in row, row
        if row.get("kind") == "contradiction":
            assert len(row["sources"]) == 2, row
            assert {source["file_name"] for source in row["sources"]} == {
                "contract.txt",
                "spec.txt",
            }, row


@pytest.mark.skipif(
    "/api/checks/{check_id}/documents/{document_id}" not in {route.path for route in app.routes},
    reason="source viewer endpoint is not implemented on this branch yet",
)
def test_source_viewer_returns_pages_and_locates_quote(client):
    result = _create(client)
    check_id = result["check_id"]
    response = client.get(f"/api/checks/{check_id}/documents/contract")
    assert response.status_code == 200, response.text
    document = response.json()
    assert document["pages"] and document["pages"][0]["page"] == 1, document
    quote = "10 рабочих дней"
    located = client.get(
        f"/api/checks/{check_id}/documents/contract", params={"quote": quote}
    )
    assert located.status_code == 200, located.text
    assert located.json()["matches"], located.json()
