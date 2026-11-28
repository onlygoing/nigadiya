"""End-to-end checks of the documented /api/checks contract.

These tests drive the HTTP surface with TestClient and assert only on the
documented response shape and on the bytes that were uploaded. They do not
import findings/checks internals, so they stay valid when the implementation
changes behind the API.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]

CONTRACT_TEXT = (
    "Договор поставки\n"
    "Страница 1\n"
    "--- page 1 ---\n"
    "п. 3.1 Срок поставки: 10 рабочих дней с даты подписания.\n"
    "Сумма договора 1 480 000,00 руб.\n"
    "--- page 2 ---\n"
    "п. 3.2 Сумма договора 1 500 000,00 руб.\n"
)

SPEC_TEXT = (
    "Техническое задание\n"
    "--- page 1 ---\n"
    "п. 2.4 Срок поставки: 10 календарных дней с даты подписания.\n"
    "Предмет: создание государственной информационной системы.\n"
)

PLAIN_TEXT = "Просто описание без чисел."

TEXTS = {
    "contract.txt": CONTRACT_TEXT,
    "spec.txt": SPEC_TEXT,
}
TEXTS_BY_ID = {
    "contract": CONTRACT_TEXT,
    "spec": SPEC_TEXT,
}

FINDING_FIELDS = (
    "id",
    "kind",
    "fragment",
    "what_is_wrong",
    "why_it_matters",
    "suggested_fix",
    "sources",
)
SOURCE_FIELDS = (
    "file_name",
    "document_id",
    "document_type",
    "page",
    "quote",
    "anchor",
    "verified",
)


@pytest.fixture
def client(monkeypatch):
    """A demo-mode client: no model key, so results are reproducible."""
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    from app.main import app

    return TestClient(app)


def _upload(name: str, text: str) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text.encode("utf-8"), "text/plain"))


def _create(client: TestClient, uploads: list, criteria: bytes | None = None) -> dict:
    files = list(uploads)
    if criteria is not None:
        files.append(("criteria", ("criteria.json", criteria, "application/json")))
    response = client.post("/api/checks", files=files)
    assert response.status_code == 200, response.text
    return response.json()


def _result(client: TestClient, check_id: str) -> dict:
    response = client.get(f"/api/checks/{check_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_two_different_terms_yield_two_verified_literal_quotes(client):
    created = _create(
        client, [_upload("contract.txt", CONTRACT_TEXT), _upload("spec.txt", SPEC_TEXT)]
    )
    result = _result(client, created["check_id"])

    assert result["status"] == "completed", result
    assert result["mode"] == "demo", result
    assert result["model_called"] is False, result
    assert result["findings"], "expected a contradiction finding"

    contradiction = next(
        (f for f in result["findings"] if f.get("kind") == "contradiction"), None
    )
    assert contradiction is not None, result["findings"]
    for field in FINDING_FIELDS:
        assert field in contradiction, f"missing finding field {field}"
        assert contradiction[field], f"empty finding field {field}"

    sources = contradiction["sources"]
    assert len(sources) == 2, "one quote from each of the two documents"
    assert {s["file_name"] for s in sources} == {"contract.txt", "spec.txt"}

    for source in sources:
        for field in SOURCE_FIELDS:
            assert field in source, f"missing source field {field}"
        assert source["verified"] is True, source
        assert isinstance(source["page"], int) and source["page"] >= 1, source
        text = TEXTS.get(source["file_name"]) or TEXTS_BY_ID.get(source["document_id"])
        assert text is not None, f"unexpected source document: {source}"
        assert source["quote"] in text, f"quote not literally in the document: {source}"


def test_file_without_numbers_completes_with_empty_findings(client):
    created = _create(client, [_upload("notes.txt", PLAIN_TEXT)])
    result = _result(client, created["check_id"])

    assert result["status"] == "completed", result
    assert result["findings"] == [], result
    assert result["mode"] == "demo", result
    assert result["model_called"] is False, result
    assert "documents" in result and "warnings" in result, result


def test_unsupported_file_fails_and_names_the_file(client):
    created = _create(client, [("files", ("malware.exe", b"MZ\x90\x00", "application/octet-stream"))])

    assert created["status"] == "failed", created
    assert "malware.exe" in created.get("error", ""), created

    result = _result(client, created["check_id"])
    assert result["status"] == "failed", result
    assert "malware.exe" in result.get("error", ""), result


def test_unknown_check_id_returns_readable_404(client):
    response = client.get("/api/checks/does-not-exist")
    assert response.status_code == 404
    assert response.json().get("error"), response.text


def test_post_and_get_agree_on_check_id_and_status(client):
    created = _create(client, [_upload("contract.txt", CONTRACT_TEXT)])
    assert created["check_id"], created
    assert created["status"] in {"completed", "failed"}, created

    result = _result(client, created["check_id"])
    assert result["check_id"] == created["check_id"]
    assert result["status"] == created["status"]


def test_criteria_upload_is_optional_and_accepted(client):
    criteria = (ROOT / "data" / "examples" / "criteria-demo-01.json").read_bytes()
    created = _create(
        client, [_upload("contract.txt", CONTRACT_TEXT)], criteria=criteria
    )
    result = _result(client, created["check_id"])
    assert result["status"] == "completed", result
