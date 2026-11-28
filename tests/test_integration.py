"""End-to-end checks of the documented /api/checks contract.

These tests drive the HTTP surface with TestClient and assert only on the
documented response shape and on the bytes that were uploaded. They do not
import findings/checks internals, so they stay valid when the implementation
changes behind the API.

Evidence rule: every ``verified`` quote must be literally present on the page
the finding names, not merely somewhere in the document.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "data" / "examples"

PAGE_MARKER = re.compile(
    r"^\s*---\s*page\s+(\d+)\s*---\s*$", re.IGNORECASE | re.MULTILINE
)

# Synthetic documents start with the page marker, as the repository examples do.
CONTRACT_TEXT = (
    "--- page 1 ---\n"
    "Договор поставки\n"
    "п. 3.1 Срок поставки: 10 рабочих дней с даты подписания.\n"
    "Сумма договора 1 480 000,00 руб.\n"
    "--- page 2 ---\n"
    "п. 3.2 Сумма договора 1 500 000,00 руб.\n"
)

SPEC_TEXT = (
    "--- page 1 ---\n"
    "Техническое задание\n"
    "п. 2.4 Срок поставки: 10 календарных дней с даты подписания.\n"
    "Предмет: создание государственной информационной системы.\n"
)

# Same contradiction, but with a preamble before the first marker. Kept only to
# reproduce the page-number shift reported to the coordinator (see xfail below).
PREAMBLE_CONTRACT_TEXT = (
    "Договор поставки\n"
    "--- page 1 ---\n"
    "п. 3.1 Срок поставки: 10 рабочих дней с даты подписания.\n"
    "--- page 2 ---\n"
    "п. 4.1 Приёмка производится по акту.\n"
)

PLAIN_TEXT = "Просто описание без чисел."

TEXTS = {"contract.txt": CONTRACT_TEXT, "spec.txt": SPEC_TEXT}
TEXTS_BY_ID = {"contract": CONTRACT_TEXT, "spec": SPEC_TEXT}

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


def _page_text(text: str, page: int) -> str | None:
    """Text of the page numbered ``page`` by an explicit ``--- page N ---`` marker."""
    matches = list(PAGE_MARKER.finditer(text))
    for index, match in enumerate(matches):
        if int(match.group(1)) == page:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            return text[match.end() : end]
    return None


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


def _assert_literal_on_page(
    sources: list[dict], texts: dict[str, str], texts_by_id: dict[str, str]
) -> None:
    """A quote is evidence only if it is literal on the page it names."""
    for source in sources:
        for field in SOURCE_FIELDS:
            assert field in source, f"missing source field {field}"
        assert source["verified"] is True, source
        assert isinstance(source["page"], int) and source["page"] >= 1, source
        text = texts.get(source["file_name"]) or texts_by_id.get(source["document_id"])
        assert text is not None, f"unexpected source document: {source}"
        page_text = _page_text(text, source["page"])
        assert page_text is not None, f"no page {source['page']} marker in: {source}"
        assert source["quote"] in page_text, (
            f"quote not literally on page {source['page']}: {source}"
        )
        assert source["anchor"] in page_text, (
            f"anchor not on page {source['page']}: {source}"
        )


def test_two_different_terms_yield_two_verified_literal_quotes(client):
    created = _create(
        client, [_upload("contract.txt", CONTRACT_TEXT), _upload("spec.txt", SPEC_TEXT)]
    )
    result = _result(client, created["check_id"])

    assert result["status"] == "completed", result
    assert result["mode"] == "demo", result
    assert result["model_called"] is False, result
    assert result["error"] is None, result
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
    _assert_literal_on_page(sources, TEXTS, TEXTS_BY_ID)

    anchors = {s["file_name"]: s["anchor"] for s in sources}
    assert anchors == {"contract.txt": "п. 3.1", "spec.txt": "п. 2.4"}, anchors


def test_real_example_files_yield_f_demo_01_with_literal_page_quotes(client):
    """The documented synthetic package is accepted with checkable evidence."""
    contract = (EXAMPLES / "TERM-DEMO-01" / "contract.txt").read_bytes()
    spec = (EXAMPLES / "TERM-DEMO-01" / "spec.txt").read_bytes()
    created = _create(
        client,
        [
            ("files", ("contract.txt", contract, "text/plain")),
            ("files", ("spec.txt", spec, "text/plain")),
        ],
    )
    result = _result(client, created["check_id"])

    assert result["status"] == "completed", result
    assert result["mode"] == "demo" and result["model_called"] is False, result
    finding = next((f for f in result["findings"] if f["id"] == "F-DEMO-01"), None)
    assert finding is not None, result["findings"]
    assert finding["kind"] == "contradiction", finding

    sources = finding["sources"]
    assert len(sources) == 2, sources
    assert {s["file_name"] for s in sources} == {"contract.txt", "spec.txt"}
    _assert_literal_on_page(
        sources,
        {"contract.txt": contract.decode("utf-8"), "spec.txt": spec.decode("utf-8")},
        {},
    )
    anchors = {s["file_name"]: s["anchor"] for s in sources}
    assert anchors == {"contract.txt": "п. 3.1", "spec.txt": "п. 2.4"}, anchors


def test_file_without_numbers_completes_with_empty_findings(client):
    created = _create(client, [_upload("notes.txt", PLAIN_TEXT)])
    result = _result(client, created["check_id"])

    assert result["status"] == "completed", result
    assert result["findings"] == [], result
    assert result["error"] is None, result
    assert result["mode"] == "demo", result
    assert result["model_called"] is False, result
    assert "documents" in result and "warnings" in result, result


def test_unsupported_file_fails_and_names_the_file(client):
    created = _create(
        client, [("files", ("malware.exe", b"MZ\x90\x00", "application/octet-stream"))]
    )

    assert created["status"] == "failed", created
    assert created["findings"] == [], created
    assert "malware.exe" in created.get("error", ""), created

    result = _result(client, created["check_id"])
    assert result["status"] == "failed", result
    assert result["findings"] == [], result
    assert isinstance(result.get("error"), str) and result["error"], result
    assert "malware.exe" in result["error"], result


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
    criteria = (EXAMPLES / "criteria-demo-01.json").read_bytes()
    created = _create(
        client, [_upload("contract.txt", CONTRACT_TEXT)], criteria=criteria
    )
    result = _result(client, created["check_id"])
    assert result["status"] == "completed", result
    assert result["criteria_set_id"] == "criteria-demo-01", result


def test_cli_reports_documented_status_sequence(tmp_path):
    """The CLI path produces the five statuses listed in the skill."""
    json_path = tmp_path / "report.json"
    md_path = tmp_path / "report.md"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "--criteria",
            str(EXAMPLES / "criteria-demo-01.json"),
            "--package",
            str(EXAMPLES / "DEMO-SET-01"),
            "--json",
            str(json_path),
            "--markdown",
            str(md_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert [row["status"] for row in report["rows"]] == [
        "conflict",
        "partial",
        "confirmed",
        "partial",
        "confirmed",
    ]
    assert md_path.read_text(encoding="utf-8").strip()


def test_preamble_before_first_page_marker_keeps_page_numbers(client):
    created = _create(
        client,
        [
            _upload("contract.txt", PREAMBLE_CONTRACT_TEXT),
            _upload("spec.txt", SPEC_TEXT),
        ],
    )
    result = _result(client, created["check_id"])
    finding = next(f for f in result["findings"] if f["kind"] == "contradiction")
    contract_source = next(
        s for s in finding["sources"] if s["file_name"] == "contract.txt"
    )
    assert contract_source["page"] == 1, contract_source
