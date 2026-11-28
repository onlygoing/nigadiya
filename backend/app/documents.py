"""Read a procurement package into documents with stable page numbers."""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .models import Document

PLAIN_SUFFIXES = {
    ".txt",
    ".md",
    ".text",
    ".log",
    ".sql",
    ".ini",
    ".cfg",
    ".json",
    ".yaml",
    ".yml",
}
DELIMITED_SUFFIXES = {".csv", ".tsv"}
SUPPORTED_SUFFIXES = (
    PLAIN_SUFFIXES
    | DELIMITED_SUFFIXES
    | {
        ".docx",
        ".xlsx",
        ".pdf",
        ".html",
        ".htm",
        ".xml",
        ".rtf",
        ".odt",
        ".ods",
        ".pptx",
    }
)
TYPE_PREFIXES = ("contract", "act", "protocol", "invoice", "waybill")
TYPE_PREFIX_ALIASES = {
    "договор": "contract",
    "контракт": "contract",
    "акт": "act",
    "протокол": "protocol",
    "счёт": "invoice",
    "счет": "invoice",
    "накладная": "waybill",
    "техзадание": "protocol",
    "тз": "protocol",
}
PAGE_MARKER = re.compile(r"^\s*---\s*page\s+(\d+)\s*---\s*$", re.IGNORECASE | re.MULTILINE)


def infer_document_type(name: str) -> str:
    stem = Path(name).stem.lower()
    for prefix in TYPE_PREFIXES:
        if stem.startswith(prefix):
            return prefix
    for prefix, value in TYPE_PREFIX_ALIASES.items():
        if stem.startswith(prefix):
            return value
    return "other"


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_delimited(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    delimiters = [",", ";", "\t"]
    delimiter = max(delimiters, key=raw[:4096].count) or ","
    reader = csv.reader(io.StringIO(raw), delimiter=delimiter)
    return "\n".join(" | ".join(row) for row in reader)


def _read_rtf(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), raw)
    raw = re.sub(r"\\[a-zA-Z]+-?\d*\s?", " ", raw)
    return re.sub(r"[{}]", "", raw)


def _read_odt(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("content.xml"))
    parts = []
    for element in root.iter():
        if _local_name(element.tag) in {"p", "h"}:
            text = "".join(element.itertext()).strip()
            if text:
                parts.append(text)
    return "\n".join(parts)


def _read_ods(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("content.xml"))
    parts: list[str] = []
    tables = [e for e in root.iter() if _local_name(e.tag) == "table"]
    for number, table in enumerate(tables, start=1):
        parts.append(f"--- page {number} ---")
        for row in table.iter():
            if _local_name(row.tag) != "table-row":
                continue
            cells: list[str] = []
            for cell in row:
                if _local_name(cell.tag) not in {"table-cell", "covered-table-cell"}:
                    continue
                value = " ".join(
                    "".join(child.itertext()).strip()
                    for child in cell.iter()
                    if _local_name(child.tag) == "p"
                )
                cells.append(value)
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _read_pptx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        names = [
            name
            for name in archive.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        ]
        names.sort(key=lambda name: int(re.search(r"\d+", name).group()))
        parts: list[str] = []
        for number, name in enumerate(names, start=1):
            root = ET.fromstring(archive.read(name))
            texts = [
                element.text
                for element in root.iter()
                if _local_name(element.tag) == "t" and element.text
            ]
            parts.append(f"--- page {number} ---")
            parts.append(" ".join(texts))
    return "\n".join(parts)


def _read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in PLAIN_SUFFIXES:
        return path.read_text(encoding="utf-8", errors="replace")
    if suffix in DELIMITED_SUFFIXES:
        return _read_delimited(path)
    if suffix == ".rtf":
        return _read_rtf(path)
    if suffix == ".odt":
        return _read_odt(path)
    if suffix == ".ods":
        return _read_ods(path)
    if suffix == ".pptx":
        return _read_pptx(path)
    if suffix == ".docx":
        from docx import Document as DocxDocument

        doc = DocxDocument(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            parts.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        return "\n".join(parts)
    if suffix == ".xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(str(path), read_only=True, data_only=True)
        parts: list[str] = []
        for sheet_index, sheet in enumerate(wb.worksheets, start=1):
            parts.append(f"--- page {sheet_index} ---")
            for row in sheet.iter_rows(values_only=True):
                parts.append(" | ".join("" if cell is None else str(cell) for cell in row))
        wb.close()
        return "\n".join(parts)
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return "\f".join(page.extract_text() or "" for page in reader.pages)
    if suffix in {".html", ".htm", ".xml"}:
        from html import unescape

        raw = path.read_text(encoding="utf-8", errors="replace")
        without_scripts = re.sub(
            r"<(script|style)\b[^>]*>.*?</\1>", " ", raw, flags=re.IGNORECASE | re.DOTALL
        )
        text = re.sub(r"<[^>]+>", " ", without_scripts)
        return unescape(text)
    raise ValueError(f"unsupported document format: {suffix}")


def split_pages(text: str) -> list[str]:
    if "\f" in text:
        pages = [page.strip() for page in text.split("\f")]
        while pages and not pages[-1]:
            pages.pop()
        return pages
    matches = list(PAGE_MARKER.finditer(text))
    if not matches:
        return [text.strip()] if text.strip() else []

    # The page number comes from the marker, so a source reference always points
    # to the page the document itself declares.
    pages: list[str] = []
    preamble = text[: matches[0].start()].strip()
    first_number = int(matches[0].group(1))
    if preamble and first_number > 1:
        pages.append(preamble)
        preamble = ""

    for index, match in enumerate(matches):
        number = int(match.group(1))
        if number < 1:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        # Keep empty pages so that page numbers stay aligned with the source.
        while len(pages) < number - 1:
            pages.append("")
        if len(pages) == number - 1:
            pages.append(body)
        elif body:
            pages[number - 1] = "\n".join(part for part in (pages[number - 1], body) if part)

    if preamble:
        if pages:
            pages[0] = "\n".join(part for part in (preamble, pages[0]) if part)
        else:
            pages.append(preamble)
    return pages


def load_documents(package_dir: str | Path) -> list[Document]:
    """Read all files in a package. manifest.json (if present) fixes ids and types."""
    root = Path(package_dir)
    if not root.is_dir():
        raise ValueError(f"package directory does not exist: {root}")

    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        entries = json.loads(manifest_path.read_text(encoding="utf-8"))
        files = [(entry["file"], entry["id"], entry.get("type") or infer_document_type(entry["file"])) for entry in entries]
    else:
        files = []
        for path in sorted(root.iterdir()):
            if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
                files.append((path.name, path.stem, infer_document_type(path.name)))

    documents: list[Document] = []
    for filename, doc_id, doc_type in files:
        pages = split_pages(_read_text(root / filename))
        if pages:
            documents.append(Document(document_id=doc_id, document_type=doc_type, pages=pages))
    return documents
