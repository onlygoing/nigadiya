"""Reproducible demo of the three /api/checks scenarios through TestClient.

Run from any directory:

    python scripts/verify_demo.py

Prints one result per scenario and exits 0 only when all three pass. No model
key is used, so the run is deterministic and needs no network access. Every
quote is checked literally on the page the finding names, not just somewhere
in the document.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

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

PLAIN_TEXT = "Просто описание без чисел."
UNSUPPORTED_NAME = "malware.exe"

TEXTS = {"contract.txt": CONTRACT_TEXT, "spec.txt": SPEC_TEXT}
TEXTS_BY_ID = {"contract": CONTRACT_TEXT, "spec": SPEC_TEXT}
EXPECTED_ANCHORS = {"contract.txt": "п. 3.1", "spec.txt": "п. 2.4"}


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def page_text(text: str, page: int) -> str | None:
    """Text of the page numbered ``page`` by an explicit marker."""
    matches = list(PAGE_MARKER.finditer(text))
    for index, match in enumerate(matches):
        if int(match.group(1)) == page:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            return text[match.end() : end]
    return None


def upload(name: str, text: str) -> tuple[str, tuple[str, bytes, str]]:
    return ("files", (name, text.encode("utf-8"), "text/plain"))


def create(client: TestClient, files: list) -> dict:
    response = client.post("/api/checks", files=files)
    expect(
        response.status_code == 200,
        f"POST /api/checks returned {response.status_code}: {response.text}",
    )
    return response.json()


def fetch(client: TestClient, check_id: str) -> dict:
    response = client.get(f"/api/checks/{check_id}")
    expect(
        response.status_code == 200,
        f"GET /api/checks/{check_id} returned {response.status_code}: {response.text}",
    )
    return response.json()


def scenario_1_contradiction(client: TestClient) -> list[str]:
    """Two different delivery terms -> a finding with two verified quotes."""
    created = create(
        client,
        [
            upload("contract.txt", CONTRACT_TEXT),
            upload("spec.txt", SPEC_TEXT),
        ],
    )
    result = fetch(client, created["check_id"])
    expect(result["status"] == "completed", f"status is {result['status']!r}")
    expect(result["mode"] == "demo", f"mode is {result['mode']!r}")
    expect(result["model_called"] is False, "model_called must be False in demo mode")
    expect(result["error"] is None, f"completed check has error: {result['error']!r}")

    finding = next(
        (f for f in result["findings"] if f.get("kind") == "contradiction"), None
    )
    expect(finding is not None, f"no contradiction finding in {result['findings']!r}")

    sources = finding["sources"]
    expect(len(sources) == 2, f"expected two sources, got {len(sources)}")
    expect(
        {s["file_name"] for s in sources} == {"contract.txt", "spec.txt"},
        f"expected one quote per document, got {[s['file_name'] for s in sources]}",
    )

    lines = [f"finding {finding['id']} ({finding['kind']}), {len(sources)} sources"]
    for source in sources:
        expect(source["verified"] is True, f"quote not verified: {source}")
        text = TEXTS.get(source["file_name"]) or TEXTS_BY_ID.get(source["document_id"])
        expect(text is not None, f"unknown source document: {source}")
        named_page = page_text(text, source["page"])
        expect(
            named_page is not None,
            f"document has no page {source['page']} marker: {source}",
        )
        expect(
            source["quote"] in named_page,
            f"quote is not literally on page {source['page']}: {source['quote']!r}",
        )
        expect(
            source["anchor"] in named_page,
            f"anchor is not on page {source['page']}: {source['anchor']!r}",
        )
        expect(
            source["anchor"] == EXPECTED_ANCHORS[source["file_name"]],
            f"unexpected anchor: {source['anchor']!r}",
        )
        lines.append(
            f"  {source['file_name']} p{source['page']} {source['anchor']} "
            f"{source['quote']!r} [verified, literal on page]"
        )
    return lines


def scenario_2_no_numbers(client: TestClient) -> list[str]:
    """A file without numbers -> completed, no findings, demo mode."""
    created = create(client, [upload("notes.txt", PLAIN_TEXT)])
    result = fetch(client, created["check_id"])
    expect(result["status"] == "completed", f"status is {result['status']!r}")
    expect(result["findings"] == [], f"findings are {result['findings']!r}")
    expect(result["error"] is None, f"completed check has error: {result['error']!r}")
    expect(result["mode"] == "demo", f"mode is {result['mode']!r}")
    expect(result["model_called"] is False, "model_called must be False in demo mode")
    return [
        "status=completed findings=0 error=None mode=demo model_called=False",
        "documents={} warnings={}".format(
            len(result["documents"]), len(result["warnings"])
        ),
    ]


def scenario_3_unsupported_file(client: TestClient) -> list[str]:
    """An unsupported .exe file -> failed with the file name in the error."""
    created = create(
        client,
        [("files", (UNSUPPORTED_NAME, b"MZ\x90\x00", "application/octet-stream"))],
    )
    expect(created["status"] == "failed", f"status is {created['status']!r}")
    expect(created["findings"] == [], f"failed check has findings: {created['findings']!r}")
    expect(
        UNSUPPORTED_NAME in created.get("error", ""),
        f"POST error does not name {UNSUPPORTED_NAME}: {created.get('error')!r}",
    )

    result = fetch(client, created["check_id"])
    expect(result["status"] == "failed", f"GET status is {result['status']!r}")
    expect(result["findings"] == [], f"failed check has findings: {result['findings']!r}")
    expect(
        isinstance(result.get("error"), str) and result["error"],
        f"failed check has no readable error: {result.get('error')!r}",
    )
    expect(
        UNSUPPORTED_NAME in result["error"],
        f"GET error does not name {UNSUPPORTED_NAME}: {result.get('error')!r}",
    )
    return [f"status=failed findings=0 error contains {UNSUPPORTED_NAME!r}"]


SCENARIOS = [
    ("two different terms in contract and spec", scenario_1_contradiction),
    ("file without numbers", scenario_2_no_numbers),
    ("unsupported .exe file", scenario_3_unsupported_file),
]


def main() -> int:
    previous_key = os.environ.get("PRECHECK_MODEL_API_KEY")
    os.environ.pop("PRECHECK_MODEL_API_KEY", None)
    try:
        client = TestClient(app)
        passed = 0
        for index, (title, scenario) in enumerate(SCENARIOS, start=1):
            try:
                lines = scenario(client)
            except Exception as exc:  # report all three results in one run
                print(f"[{index}/3] {title}: FAIL - {exc}")
            else:
                passed += 1
                print(f"[{index}/3] {title}: PASS")
                for line in lines:
                    print(f"    {line}")
        print(f"\n{passed}/3 scenarios passed")
        return 0 if passed == len(SCENARIOS) else 1
    finally:
        if previous_key is not None:
            os.environ["PRECHECK_MODEL_API_KEY"] = previous_key


if __name__ == "__main__":
    raise SystemExit(main())
