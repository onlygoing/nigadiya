"""Build the confirmation matrix, gaps, contradictions and rule results."""

from __future__ import annotations

from typing import Any

from .criteria import CriteriaSet
from .documents import Document
from .extraction import distinct_sources, distinct_values, extract_facts
from .formula import apply_compare, evaluate, parse_expression
from .models import Calculation, Contradiction, Fact, Gap, MatrixRow, Report


def _is_satisfied(item: dict[str, Any], facts: list[Fact]) -> bool:
    needed = int(item.get("min_count", 1))
    # min_count means independent confirmations, not repeated mentions.
    return distinct_sources(facts) >= needed


def build_report(criteria_set: CriteriaSet, documents: list[Document]) -> Report:
    rows: list[MatrixRow] = []
    gaps: list[Gap] = []
    contradictions: list[Contradiction] = []
    calculations: list[Calculation] = []

    for criterion in criteria_set.criteria:
        facts = extract_facts(criterion, documents)
        required = [item for item in criterion.evidence if item.get("required", False)]
        if not required:
            # Without an explicit required role the criterion cannot be confirmed
            # by an empty package: every declared role is treated as required.
            required = list(criterion.evidence)
        # A role with min_count is a set of independent confirmations, not an
        # alternative measurement, so differing values there are not a conflict.
        multi_roles = {item["role"] for item in criterion.evidence if int(item.get("min_count", 1)) > 1}
        conflicting = {
            role
            for role, role_facts in facts.items()
            if role not in multi_roles and len(distinct_values(role_facts)) > 1
        }
        satisfied = {
            item["role"]: _is_satisfied(item, facts.get(item["role"], [])) for item in required
        }
        missing_roles = [role for role, ok in satisfied.items() if not ok]

        for item in required:
            role = item["role"]
            allowed = set(item.get("document_types", []))
            has_documents = any(d.document_type in allowed for d in documents) if allowed else True
            if not satisfied[role]:
                found = distinct_sources(facts.get(role, []))
                needed = int(item.get("min_count", 1))
                if not has_documents:
                    gaps.append(
                        Gap("missing_document", criterion.id, role,
                            "no document of the required type in the package")
                    )
                elif found:
                    gaps.append(
                        Gap("insufficient_evidence", criterion.id, role,
                            f"found {found} of {needed} required facts with a source reference")
                    )
                else:
                    gaps.append(
                        Gap("missing_evidence", criterion.id, role,
                            "no fact found with a source reference")
                    )

        for role in sorted(conflicting):
            contradictions.append(Contradiction(criterion.id, role, facts[role]))

        has_any = {item["role"]: bool(facts.get(item["role"])) for item in required}
        if conflicting:
            status = "conflict"
        elif required and all(satisfied.values()):
            status = "confirmed"
        elif any(has_any.values()):
            status = "partial"
        else:
            status = "missing"

        rule_result = "not_evaluated"
        if criterion.rule:
            rule = criterion.rule
            role = rule["bind"]
            role_facts = facts.get(role, [])
            if role in conflicting:
                rule_result = "unknown"
            elif not role_facts:
                rule_result = "not_evaluated"
            elif len(distinct_values(role_facts)) > 1:
                # Several independent values: comparing the first one would invent a choice.
                rule_result = "unknown"
            else:
                rule_result = apply_compare(
                    role_facts[0].value,
                    {"op": rule["op"], "threshold": rule["threshold"]},
                )
        elif criterion.formula:
            formula = criterion.formula
            roles = {item["role"] for item in criterion.evidence}
            node = parse_expression(formula["expr"], roles)
            inputs: dict[str, float] = {}
            unknown_inputs: dict[str, str] = {}
            for role in roles:
                values = distinct_values(facts.get(role, []))
                if len(values) == 1:
                    inputs[role] = values[0]
                elif not values:
                    inputs[role] = None  # type: ignore[assignment]
                    unknown_inputs[role] = "no fact with a source reference"
                else:
                    inputs[role] = None  # type: ignore[assignment]
                    unknown_inputs[role] = "conflicting values; no single input"
            usable = {k: v for k, v in inputs.items() if v is not None}
            value = evaluate(node, usable)
            rule_result = apply_compare(value, formula.get("compare"))
            sources = {
                role: facts[role][0].source.label()
                for role in usable
                if facts.get(role)
            }
            source_fragments = {
                role: facts[role][0].source.fragment
                for role in usable
                if facts.get(role)
            }
            calculations.append(
                Calculation(
                    criterion_id=criterion.id,
                    expression=formula["expr"],
                    value=value,
                    unit=formula["expected_unit"],
                    compare_result=rule_result,
                    inputs={k: v for k, v in inputs.items() if v is not None},
                    sources=sources,
                    source_fragments=source_fragments,
                    unknown_inputs=unknown_inputs,
                )
            )

        note = ""
        if status == "conflict":
            note = "Conflicting values kept as-is; no most-likely value was chosen."
        elif missing_roles:
            note = "Missing: " + ", ".join(missing_roles)

        rows.append(
            MatrixRow(
                criterion_id=criterion.id,
                title=criterion.title,
                status=status,
                findings={role: list(role_facts) for role, role_facts in facts.items() if role_facts},
                missing_roles=missing_roles,
                rule_result=rule_result,
                note=note,
            )
        )

    return Report(
        criteria_set_id=criteria_set.criteria_set_id,
        rows=rows,
        gaps=gaps,
        contradictions=contradictions,
        calculations=calculations,
    )
