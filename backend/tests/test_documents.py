"""Tests for the expanded set of document formats."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

import pytest

from app.documents import SUPPORTED_SUFFIXES, _read_text, load_documents


@pytest.mark.parametrize(
    ("suffix", "content", "expected"),
    [
        (".csv", "role,value\namount,100\n", "amount | 100"),
        (".tsv", "role\tvalue\namount\t100\n", "amount | 100"),
        (".yaml", "amount: 100\n", "amount: 100"),
        (".json", '{"amount": 100}', '"amount": 100'),
        (".log", "amount 100\n", "amount 100"),
        (".sql", "SELECT 100;\n", "SELECT 100;"),
        (".ini", "[amount]\nvalue=100\n", "value=100"),
        (".text", "amount 100\n", "amount 100"),
    ],
)
def test_plain_formats(tmp_path: Path, suffix: str, content: str, expected: str):
    path = tmp_path / f"contract{suffix}"
    path.write_text(content, encoding="utf-8")
    assert expected in _read_text(path)


def test_rtf_is_stripped(tmp_path: Path):
    path = tmp_path / "contract.rtf"
    path.write_text(r"{\rtf1\ansi Сумма \b 100\b0 руб.}", encoding="utf-8")
    text = _read_text(path)
    assert "Сумма" in text and "100" in text
    assert "\\b" not in text


def _write_zip(path: Path, entries: dict[str, str]) -> None:
    with ZipFile(path, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)


def test_odt_text(tmp_path: Path):
    path = tmp_path / "contract.odt"
    _write_zip(
        path,
        {
            "content.xml": (
                '<?xml version="1.0"?>'
                '<office:document-content '
                'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
                "<office:body><office:text>"
                "<text:p>Сумма договора 100</text:p>"
                "</office:text></office:body></office:document-content>"
            )
        },
    )
    assert "Сумма договора 100" in _read_text(path)


def test_ods_cells(tmp_path: Path):
    path = tmp_path / "act.ods"
    _write_zip(
        path,
        {
            "content.xml": (
                '<?xml version="1.0"?>'
                '<office:document-content '
                'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
                'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
                'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
                "<office:body><office:spreadsheet>"
                '<table:table table:name="Лист1">'
                "<table:table-row>"
                '<table:table-cell><text:p>amount</text:p></table:table-cell>'
                '<table:table-cell><text:p>100</text:p></table:table-cell>'
                "</table:table-row>"
                "</table:table>"
                "</office:spreadsheet></office:body></office:document-content>"
            )
        },
    )
    text = _read_text(path)
    assert "amount" in text and "100" in text and " | " in text


def test_pptx_slides(tmp_path: Path):
    path = tmp_path / "protocol.pptx"
    _write_zip(
        path,
        {
            "ppt/slides/slide1.xml": (
                '<?xml version="1.0"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r>"
                "<a:t>Срок поставки 30 дней</a:t>"
                "</a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
            )
        },
    )
    assert "Срок поставки 30 дней" in _read_text(path)


def test_load_documents_uses_shared_suffixes(tmp_path: Path):
    (tmp_path / "contract.csv").write_text("amount,100\n", encoding="utf-8")
    assert ".csv" in SUPPORTED_SUFFIXES
    assert ".odt" in SUPPORTED_SUFFIXES
    documents = load_documents(tmp_path)
    assert [document.document_id for document in documents] == ["contract"]
