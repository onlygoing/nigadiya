"""Adaptive masking of confidential fragments before a global model call."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .model_config import PrivacyLevel


@dataclass
class RedactionReport:
    redacted_count: int = 0
    categories: list[str] = field(default_factory=list)
    dropped_fragments: int = 0

    def to_dict(self) -> dict:
        return {
            "redacted_count": self.redacted_count,
            "categories": sorted(set(self.categories)),
            "dropped_fragments": self.dropped_fragments,
        }


PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("inn", re.compile(r"\b\d{10}(?:\d{2})?\b")),
    (
        "phone",
        re.compile(r"\+7[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}"),
    ),
    ("fio", re.compile(r"\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.")),
    ("requisites", re.compile(r"\b(?:р/с|сч[её]т|БИК|КПП|ОГРН)\b[^\n]{0,40}", re.I)),
    (
        "address",
        re.compile(r"\b(?:ул\.|улица|проспект|пр-т|д\.|дом)\s+[^\n,]{2,40}", re.I),
    ),
]

AMOUNT = re.compile(r"\b\d[\d\s]*(?:[.,]\d+)?\s*(?:руб|₽|тыс|млн)\b", re.I)


def redact(text: str, level: PrivacyLevel) -> tuple[str, RedactionReport]:
    report = RedactionReport()
    if level == PrivacyLevel.OFF:
        return text, report

    safe = text
    for category, pattern in PATTERNS:
        safe, count = pattern.subn(f"[{category.upper()}]", safe)
        if count:
            report.redacted_count += count
            report.categories.append(category)

    if level == PrivacyLevel.STRICT:
        paragraphs: list[str] = []
        for paragraph in safe.split("\n\n"):
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            kept: list[str] = []
            for sentence in sentences:
                if AMOUNT.search(sentence):
                    kept.append("[DROPPED_SENSITIVE_FRAGMENT]")
                    report.dropped_fragments += 1
                else:
                    kept.append(sentence)
            paragraphs.append(" ".join(kept))
        safe = "\n\n".join(paragraphs)
    return safe, report
