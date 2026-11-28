"""Read a procurement package into documents with stable page numbers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Document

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


def _read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8")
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
            if path.is_file() and path.suffix.lower() in {".txt", ".md", ".docx", ".xlsx", ".pdf"}:
                files.append((path.name, path.stem, infer_document_type(path.name)))

    documents: list[Document] = []
    for filename, doc_id, doc_type in files:
        pages = split_pages(_read_text(root / filename))
        if pages:
            documents.append(Document(document_id=doc_id, document_type=doc_type, pages=pages))
    return documents
