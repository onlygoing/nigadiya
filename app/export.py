"""Traceable JSON and human-readable exports. No verdicts are produced."""

from __future__ import annotations

import json

from .models import Fact, Report


def to_json(report: Report) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def _fact_line(fact: Fact) -> str:
    source = fact.source
    return (
        f"- {fact.value:g} {fact.unit} — `{source.label()}`, "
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
        "## Confirmation matrix",
        "",
        "| Criterion | Requirement | Status | Rule result |",
        "|---|---|---|---|",
    ]
    for row in report.rows:
        requirement = row.title.replace("|", "\\|")
        lines.append(f"| {row.criterion_id} | {requirement} | {row.status} | {row.rule_result} |")

    lines.extend(["", "## Findings with sources", ""])
    for row in report.rows:
        lines.extend([f"### {row.criterion_id} — {row.title}", "", f"Status: `{row.status}`", ""])
        if row.findings:
            lines.append("| Role | Value | Source |")
            lines.append("|---|---|---|")
            for role, facts in row.findings.items():
                for fact in facts:
                    value = f"{fact.value:g} {fact.unit}"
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
        lines.append("| Criterion | Expression | Inputs | Value | Compare |")
        lines.append("|---|---|---|---|---|")
        for calc in report.calculations:
            inputs = ", ".join(f"{k}={v:g}" for k, v in calc.inputs.items())
            value = "unknown" if calc.value is None else f"{calc.value:g} {calc.unit}"
            lines.append(
                f"| {calc.criterion_id} | `{calc.expression}` | {inputs} | {value} | {calc.compare_result} |"
            )
    else:
        lines.append("No formulas in this criteria set.")
    lines.append("")
    return "\n".join(lines)
