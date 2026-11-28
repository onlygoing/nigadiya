"""Traceable JSON and human-readable exports. No verdicts are produced."""

from __future__ import annotations

import json

from .models import Fact, Report


def to_json(report: Report) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def _fmt_number(value: float) -> str:
    if abs(value) >= 1000 and float(value).is_integer():
        return str(int(value))
    return f"{value:g}"


def _fact_line(fact: Fact) -> str:
    source = fact.source
    return (
        f"- {_fmt_number(fact.value)} {fact.unit} — `{source.label()}`, "
        f"fragment: \"{source.fragment[:160]}\""
    )


def to_markdown(report: Report) -> str:
    lines = [
        "# Preliminary procurement pre-check report",
        "",
        f"Criteria set: `{report.criteria_set_id}`",
        "",
        "This is a preliminary check for an authorised specialist. "
        "It does not decide whether the application complies.",
        "",
        "> Generated with AI. This report is informational only and is not a "
        "legal opinion; a specialist must verify the result.",
        "",
        "## Confirmation matrix",
        "",
        "Each row answers three questions: what the criterion requires, "
        "what was found, and where it was found.",
        "",
        "| Criterion | Requirement | Found | Where | Status | Rule result |",
        "|---|---|---|---|---|---|",
    ]
    for row in report.rows:
        requirement = row.title.replace("|", "\\|")
        found_parts: list[str] = []
        where_parts: list[str] = []
        for role, facts in row.findings.items():
            values = ", ".join(f"{_fmt_number(fact.value)} {fact.unit}" for fact in facts)
            found_parts.append(f"{role}: {values}")
            for fact in facts:
                label = fact.source.label()
                if label not in where_parts:
                    where_parts.append(label)
        found = "; ".join(found_parts).replace("|", "\\|") or "—"
        where = "; ".join(where_parts).replace("|", "\\|") or "—"
        lines.append(
            f"| {row.criterion_id} | {requirement} | {found} | {where} | "
            f"{row.status} | {row.rule_result} |"
        )

    lines.extend(["", "## Findings with sources", ""])
    for row in report.rows:
        lines.extend([f"### {row.criterion_id} — {row.title}", "", f"Status: `{row.status}`", ""])
        if row.findings:
            lines.append("| Role | Value | Source |")
            lines.append("|---|---|---|")
            for role, facts in row.findings.items():
                for fact in facts:
                    value = f"{_fmt_number(fact.value)} {fact.unit}"
                    source = f"`{fact.source.label()}` — {fact.source.fragment[:100]}"
                    lines.append(f"| {role} | {value} | {source.replace('|', chr(92) + '|')} |")
        else:
            lines.append("No facts with a source reference were found.")
        if row.missing_roles:
            lines.append("")
            lines.append("Missing roles: " + ", ".join(f"`{r}`" for r in row.missing_roles))
        if row.note:
            lines.extend(["", row.note])
        lines.append("")

    lines.extend(["## Gaps", ""])
    if report.gaps:
        lines.append("| Kind | Criterion | Role | Reason |")
        lines.append("|---|---|---|---|")
        for gap in report.gaps:
            lines.append(f"| {gap.kind} | {gap.criterion_id} | {gap.role} | {gap.reason} |")
    else:
        lines.append("No gaps detected.")
    lines.append("")

    lines.extend(["## Contradictions", ""])
    if report.contradictions:
        for contradiction in report.contradictions:
            lines.extend(
                [f"**{contradiction.criterion_id} — {contradiction.role}**: both values are kept.", ""]
            )
            lines.extend(_fact_line(fact) for fact in contradiction.values)
            lines.append("")
    else:
        lines.extend(["No contradictions detected.", ""])

    lines.extend(["## Calculations", ""])
    if report.calculations:
        lines.append("| Criterion | Expression | Inputs | Sources | Value | Compare |")
        lines.append("|---|---|---|---|---|---|")
        for calc in report.calculations:
            inputs = ", ".join(f"{k}={v:g}" for k, v in calc.inputs.items())
            sources = ", ".join(
                f"{k}: {v} — {calc.source_fragments[k][:80]}"
                if k in calc.source_fragments
                else f"{k}: {v}"
                for k, v in calc.sources.items()
            ) or "—"
            value = "unknown" if calc.value is None else f"{_fmt_number(calc.value)} {calc.unit}"
            lines.append(
                f"| {calc.criterion_id} | `{calc.expression}` | {inputs} | {sources} | "
                f"{value} | {calc.compare_result} |"
            )
            for role, reason in calc.unknown_inputs.items():
                lines.append("")
                lines.append(f"Unknown input `{role}`: {reason}.")
    else:
        lines.append("No formulas in this criteria set.")
    lines.append("")
    return "\n".join(lines)
