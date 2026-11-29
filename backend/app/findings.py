"""Findings whose quotes are checked against the extracted document text.

A finding is not accepted unless at least one of its quoted sources really
occurs in the document it names. This is a hard rule for both the model path
and the deterministic demo path.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable

from .models import Document

_ANCHOR = re.compile(r"(?:п\.?|пункт)\s*\d+(?:\.\d+)*", re.IGNORECASE)
_TERM = re.compile(
    r"срок[^\n]{0,160}?(\d{1,3})\s*(рабочих|календарных)\s*дней",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class FindingSource:
    file_name: str
    document_id: str
    document_type: str
    page: int
    quote: str
    anchor: str = ""
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_name": self.file_name,
            "document_id": self.document_id,
            "document_type": self.document_type,
            "page": self.page,
            "quote": self.quote,
            "anchor": self.anchor,
            "verified": self.verified,
        }


@dataclass
class Finding:
    id: str
    kind: str
    fragment: str
    what_is_wrong: str
    why_it_matters: str
    suggested_fix: str
    sources: list[FindingSource] = field(default_factory=list)
    related_criterion: str | None = None
    analog: dict[str, Any] | None = None
    regulation: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "fragment": self.fragment,
            "what_is_wrong": self.what_is_wrong,
            "why_it_matters": self.why_it_matters,
            "suggested_fix": self.suggested_fix,
            "sources": [source.to_dict() for source in self.sources],
            "related_criterion": self.related_criterion,
            "analog": self.analog,
            "regulation": self.regulation,
        }


def _resolve_document(
    source: FindingSource,
    by_id: dict[str, Document],
    file_names: dict[str, str] | None,
) -> Document | None:
    """Resolve a model-supplied source to an uploaded document.

    Models sometimes put the document heading in ``document_id`` and append a
    document type to the file name. Fall back to a normalized name, then to a
    quote that occurs literally on the named page of exactly one document.
    """
    document = by_id.get(source.document_id)
    if document is not None:
        return document

    wanted = _normalize(source.file_name).casefold()
    wanted = re.sub(r"\s*\([^)]*\)\s*$", "", wanted)
    wanted = re.sub(r"\.[a-z0-9]+$", "", wanted)
    if wanted:
        candidates: list[Document] = []
        for doc_id, doc in by_id.items():
            uploaded = file_names.get(doc_id, "") if file_names else ""
            names = {
                _normalize(doc_id).casefold(),
                _normalize(uploaded).casefold(),
                _normalize(Path(uploaded).stem).casefold(),
            }
            if wanted in names:
                candidates.append(doc)
        if len(candidates) == 1:
            return candidates[0]

    quote = _normalize(source.quote)
    if len(quote) >= 8:
        matches = [
            doc
            for doc in by_id.values()
            if 1 <= source.page <= len(doc.pages)
            and quote in _normalize(doc.pages[source.page - 1])
        ]
        if len(matches) == 1:
            return matches[0]
    return None


def verify_quotes(
    findings: Iterable[Finding], documents: Iterable[Document], file_names: dict[str, str] | None = None
) -> list[Finding]:
    """Keep only findings with at least one quote that is literally in the text."""
    by_id = {document.document_id: document for document in documents}
    verified_findings: list[Finding] = []

    for finding in findings:
        verified_sources: list[FindingSource] = []
        for source in finding.sources:
            document = _resolve_document(source, by_id, file_names)
            if document is None:
                continue
            if not 1 <= source.page <= len(document.pages):
                continue
            page_text = _normalize(document.pages[source.page - 1])
            quote = _normalize(source.quote)
            # A single number is not a quote; it can be found anywhere by chance.
            if len(quote) < 8:
                continue
            if quote not in page_text:
                continue
            anchor = _normalize(source.anchor)
            if anchor and _ANCHOR.fullmatch(anchor) and anchor not in page_text:
                continue
            verified_sources.append(replace(source, verified=True, document_id=document.document_id, file_name=(file_names or {}).get(document.document_id, source.file_name)))
        if verified_sources:
            verified_findings.append(replace(finding, sources=verified_sources))
    return verified_findings


def findings_from_payload(payload: dict[str, Any]) -> list[Finding]:
    """Convert a model response into findings; quotes are verified by the caller."""
    findings: list[Finding] = []
    for index, raw in enumerate(payload.get("findings", []), start=1):
        sources = [
            FindingSource(
                file_name=str(item.get("file_name", "")),
                document_id=str(item.get("document_id", "")),
                document_type=str(item.get("document_type", "other")),
                page=int(item.get("page", 1)),
                quote=str(item.get("quote", "")),
                anchor=str(item.get("anchor", "")),
            )
            for item in raw.get("sources", [])
        ]
        findings.append(
            Finding(
                id=str(raw.get("id") or f"F-{index:02d}"),
                kind=str(raw.get("kind", "ambiguity")),
                fragment=str(raw.get("fragment", "")),
                what_is_wrong=str(raw.get("what_is_wrong", "")),
                why_it_matters=str(raw.get("why_it_matters", "")),
                suggested_fix=str(raw.get("suggested_fix", "")),
                sources=sources,
                related_criterion=raw.get("related_criterion"),
                analog=raw.get("analog"),
                regulation=raw.get("regulation"),
            )
        )
    return findings


def validate_regulations(
    findings: Iterable[Finding], registry: dict[str, Any] | None
) -> tuple[list[Finding], list[str]]:
    """Remove unverified regulation references and report why they were removed."""
    entries = (registry or {}).get("entries", [])
    allowed = {
        (str(item.get("code", "")), str(item.get("clause", "")))
        for item in entries
        if isinstance(item, dict) and item.get("code") and item.get("clause")
    }
    cleaned: list[Finding] = []
    warnings: list[str] = []
    for finding in findings:
        regulation = finding.regulation
        if not regulation:
            cleaned.append(finding)
            continue
        key = (str(regulation.get("code", "")), str(regulation.get("clause", "")))
        if key in allowed:
            cleaned.append(finding)
        else:
            warnings.append(
                f"Normative reference not verified for {finding.id}: "
                f"{' '.join(part for part in key if part) or 'invalid reference'}"
            )
            cleaned.append(replace(finding, regulation=None))
    return cleaned, warnings


def _anchor_for(page_text: str, start: int) -> str:
    line_start = page_text.rfind("\n", 0, start) + 1
    line_end = page_text.find("\n", start)
    line = page_text[line_start : line_end if line_end != -1 else len(page_text)]
    match = _ANCHOR.search(line)
    return match.group(0) if match else ""


def _term_matches(documents: list[Document]) -> list[tuple[Document, int, str, str, str]]:
    matches: list[tuple[Document, int, str, str, str]] = []
    for document in documents:
        for page_number, page_text in enumerate(document.pages, start=1):
            for match in _TERM.finditer(page_text):
                quote = match.group(0).strip()
                matches.append(
                    (
                        document,
                        page_number,
                        quote,
                        match.group(2).casefold(),
                        _anchor_for(page_text, match.start()),
                    )
                )
    return matches


def _file_name(document: Document, file_names: dict[str, str] | None) -> str:
    if file_names and document.document_id in file_names:
        return file_names[document.document_id]
    return f"{document.document_id}.txt"


def analyze_documents(
    documents: list[Document],
    file_names: dict[str, str] | None = None,
    model_payload: dict[str, Any] | None = None,
) -> list[Finding]:
    """Return findings from the model payload, or a labelled demo contradiction."""
    if model_payload is not None:
        return findings_from_payload(model_payload)

    matches = _term_matches(documents)
    working = next((m for m in matches if m[3] == "рабочих"), None)
    calendar = next(
        (m for m in matches if m[3] == "календарных" and m[0].document_id != working[0].document_id),
        None,
    ) if working else None
    if working is None or calendar is None:
        return []

    def source(match: tuple[Document, int, str, str, str]) -> FindingSource:
        document, page, quote, _term, anchor = match
        return FindingSource(
            file_name=_file_name(document, file_names),
            document_id=document.document_id,
            document_type=document.document_type,
            page=page,
            quote=quote,
            anchor=anchor,
        )

    return [
        Finding(
            id="F-DEMO-01",
            kind="contradiction",
            fragment=f"{working[2]} / {calendar[2]}",
            what_is_wrong=(
                "Один и тот же этап поставки описан разными сроками: "
                "в рабочих днях и в календарных днях."
            ),
            why_it_matters=(
                "Календарный срок длиннее рабочего, поэтому дата завершения этапа "
                "и обязательства сторон расходятся."
            ),
            suggested_fix=(
                "Выбрать один тип дней в договоре и техническом задании, "
                "пересчитать дату и согласовать редакцию."
            ),
            sources=[source(working), source(calendar)],
        )
    ]
