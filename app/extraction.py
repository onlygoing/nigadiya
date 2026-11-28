"""Rule-based fact extraction. A fact is created only with a real source reference."""

from __future__ import annotations

import re

from .models import Criterion, Document, Fact, SourceRef

PATTERNS: dict[str, re.Pattern[str]] = {
    "RUB": re.compile(r"(?P<num>\d[\d\s]*[,.]\d{2})\s*(?:руб\.?|₽)", re.IGNORECASE),
    "pcs": re.compile(r"(?P<num>\d[\d\s]*)\s*(?:шт\.?|единиц|ед\.)", re.IGNORECASE),
    "day": re.compile(r"(?P<num>\d{1,3})\s*(?:календарных\s+дней|дней|дн\.)", re.IGNORECASE),
    "count": re.compile(r"(?P<num>\d{1,5})\s*(?:подтверждени\w*|позици\w*|пункт\w*)", re.IGNORECASE),
    "ratio": re.compile(r"(?P<num>0[,.]\d{1,4}|1[,.]\d{1,4})", re.IGNORECASE),
}


def normalize_number(raw: str) -> float | None:
    cleaned = raw.replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def extract_facts(criterion: Criterion, documents: list[Document]) -> dict[str, list[Fact]]:
    """Extract candidate facts per role. Every returned Fact has a SourceRef."""
    result: dict[str, list[Fact]] = {item["role"]: [] for item in criterion.evidence}

    for item in criterion.evidence:
        role = item["role"]
        unit = item.get("unit", criterion.unit)
        allowed = set(item.get("document_types", []))
        keywords = [word.casefold() for word in item.get("keywords", [])]
        pattern = PATTERNS.get(unit)
        if pattern is None:
            continue

        for document in documents:
            if allowed and document.document_type not in allowed:
                continue
            for page_number, page_text in enumerate(document.pages, start=1):
                for fragment in re.split(r"[.;\n]+", page_text):
                    fragment = fragment.strip()
                    if not fragment:
                        continue
                    if keywords and not any(word in fragment.casefold() for word in keywords):
                        continue
                    for match in pattern.finditer(fragment):
                        value = normalize_number(match.group("num"))
                        if value is None:
                            continue
                        source = SourceRef(
                            document_id=document.document_id,
                            document_type=document.document_type,
                            page=page_number,
                            fragment=fragment[:400],
                        )
                        # Hard rule: no source -> no fact. Source is always set here.
                        result[role].append(Fact(role=role, value=value, unit=unit, source=source))
    return result


def distinct_values(facts: list[Fact]) -> list[float]:
    seen: dict[float, float] = {}
    for fact in facts:
        seen.setdefault(round(fact.value, 6), fact.value)
    return list(seen.values())
