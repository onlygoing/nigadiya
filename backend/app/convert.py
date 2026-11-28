"""Convert a document package into plain text an LLM can read with citations.

The output keeps document ids, declared document types and exact page text.
It never invents facts: only text extracted from the supplied files is emitted.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from .documents import _read_text, infer_document_type, split_pages

SUPPORTED_SUFFIXES = (".txt", ".md", ".docx", ".xlsx", ".pdf")
BLANK_RUN = re.compile(r"\n{3,}")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


@dataclass(frozen=True)
class ConvertedDocument:
    file_name: str
    document_id: str
    document_type: str
    pages: list[dict[str, str | int]]

    @property
    def text(self) -> str:
        return render_document(self)


@dataclass(frozen=True)
class ConversionResult:
    documents: list[ConvertedDocument]

    @property
    def text(self) -> str:
        return "\n\n".join(document.text for document in self.documents)

    def to_dict(self) -> dict:
        return {
            "documents": [
                {**asdict(document), "text": document.text}
                for document in self.documents
            ],
            "text": self.text,
        }


def normalize_page(text: str) -> str:
    """Normalise whitespace without changing the words used for exact quotes."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    cleaned = CONTROL_CHARS.sub(" ", cleaned)
    return BLANK_RUN.sub("\n\n", cleaned).strip()


def convert_files(paths: Iterable[str | Path]) -> ConversionResult:
    """Read supported files in order and keep one stable id per file."""
    documents: list[ConvertedDocument] = []
    used_ids: set[str] = set()

    for raw_path in paths:
        path = Path(raw_path)
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise ValueError(f"Unsupported file: {path.name}")
        if not path.is_file():
            raise ValueError(f"File not found: {path}")

        base_id = path.stem
        document_id = base_id
        index = 2
        while document_id in used_ids:
            document_id = f"{base_id}-{suffix.lstrip('.')}-{index}"
            index += 1
        used_ids.add(document_id)

        pages = split_pages(_read_text(path))
        documents.append(
            ConvertedDocument(
                file_name=path.name,
                document_id=document_id,
                document_type=infer_document_type(path.name),
                pages=[
                    {"page": number, "text": normalize_page(text)}
                    for number, text in enumerate(pages, start=1)
                ],
            )
        )
    return ConversionResult(documents=documents)


def render_document(document: ConvertedDocument) -> str:
    lines = [
        f"=== FILE: {document.file_name}",
        f"=== ID: {document.document_id}",
        f"=== TYPE: {document.document_type}",
    ]
    for page in document.pages:
        lines.append(f"=== PAGE {page['page']}")
        lines.append(str(page["text"]))
    lines.append("=== END FILE")
    return "\n".join(lines)


def collect_paths(inputs: Iterable[str | Path]) -> list[Path]:
    """Expand directories into supported files, sorted by name."""
    paths: list[Path] = []
    for raw in inputs:
        path = Path(raw)
        if path.is_dir():
            paths.extend(
                sorted(
                    (item for item in path.iterdir() if item.is_file()),
                    key=lambda item: item.name.lower(),
                )
            )
        else:
            paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.convert",
        description="Convert documents into traceable text for LLM prompts.",
    )
    parser.add_argument("inputs", nargs="+", help="files or directories")
    parser.add_argument("-o", "--output", help="write here instead of stdout")
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="text with markers (default) or JSON with pages",
    )
    args = parser.parse_args(argv)

    try:
        result = convert_files(collect_paths(args.inputs))
    except ValueError as error:
        print(f"convert: {error}", file=sys.stderr)
        return 2

    payload = (
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
        if args.format == "json"
        else result.text
    )
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
