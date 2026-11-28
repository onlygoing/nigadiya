"""Domain models. Every fact carries its source; no source, no confirmation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SourceRef:
    document_id: str
    document_type: str
    page: int
    fragment: str

    def label(self) -> str:
        return f"{self.document_id} (p.{self.page})"


@dataclass(frozen=True)
class Fact:
    role: str
    value: float
    unit: str
    source: SourceRef

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "value": self.value,
            "unit": self.unit,
            "source": {
                "document_id": self.source.document_id,
                "document_type": self.source.document_type,
                "page": self.source.page,
                "fragment": self.source.fragment,
            },
        }


@dataclass
class Criterion:
    id: str
    title: str
    unit: str
    evidence: list[dict[str, Any]]
    rule: dict[str, Any] | None = None
    formula: dict[str, Any] | None = None


@dataclass
class CriteriaSet:
    criteria_set_id: str
    version: str
    case: str
    units: list[str]
    criteria: list[Criterion]


@dataclass
class Document:
    document_id: str
    document_type: str
    pages: list[str]


@dataclass
class MatrixRow:
    criterion_id: str
    title: str
    status: str
    findings: dict[str, list[Fact]] = field(default_factory=dict)
    missing_roles: list[str] = field(default_factory=list)
    rule_result: str = "not_evaluated"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "title": self.title,
            "status": self.status,
            "findings": {role: [f.to_dict() for f in facts] for role, facts in self.findings.items()},
            "missing_roles": self.missing_roles,
            "rule_result": self.rule_result,
            "note": self.note,
        }


@dataclass
class Gap:
    kind: str
    criterion_id: str
    role: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "criterion_id": self.criterion_id,
            "role": self.role,
            "reason": self.reason,
        }


@dataclass
class Contradiction:
    criterion_id: str
    role: str
    values: list[Fact]

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "role": self.role,
            "values": [f.to_dict() for f in self.values],
        }


@dataclass
class Calculation:
    criterion_id: str
    expression: str
    value: float | None
    unit: str
    compare_result: str
    inputs: dict[str, float]
    sources: dict[str, str] = field(default_factory=dict)
    source_fragments: dict[str, str] = field(default_factory=dict)
    unknown_inputs: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "expression": self.expression,
            "value": self.value,
            "unit": self.unit,
            "compare_result": self.compare_result,
            "inputs": self.inputs,
            "sources": self.sources,
            "source_fragments": self.source_fragments,
            "unknown_inputs": self.unknown_inputs,
        }


@dataclass
class Report:
    criteria_set_id: str
    rows: list[MatrixRow]
    gaps: list[Gap] = field(default_factory=list)
    contradictions: list[Contradiction] = field(default_factory=list)
    calculations: list[Calculation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "criteria_set_id": self.criteria_set_id,
            "rows": [r.to_dict() for r in self.rows],
            "gaps": [g.to_dict() for g in self.gaps],
            "contradictions": [c.to_dict() for c in self.contradictions],
            "calculations": [c.to_dict() for c in self.calculations],
        }
