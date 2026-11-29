"""Load criteria and formulas as data, with validation before any check runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .formula import parse_expression, role_names
from .models import CriteriaSet, Criterion

KNOWN_UNITS = {"RUB", "pcs", "day", "count", "ratio"}
KNOWN_DOC_TYPES = {"contract", "act", "protocol", "invoice", "waybill", "other"}


def parse_criteria_data(text: str) -> dict[str, Any]:
    """Parse criteria text as either JSON or the human-readable TXT format."""
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")):
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("criteria JSON must be an object")
        return data
    from .criteria_txt import parse_criteria_txt

    return parse_criteria_txt(text)


def load_criteria(path: str | Path) -> CriteriaSet:
    text = Path(path).read_text(encoding="utf-8-sig")
    return parse_criteria(parse_criteria_data(text))


def parse_criteria(data: dict[str, Any]) -> CriteriaSet:
    for key in ("criteria_set_id", "version", "case", "units", "criteria"):
        if key not in data:
            raise ValueError(f"criteria set is missing required field: {key}")

    units = list(data["units"])
    unknown = set(units) - KNOWN_UNITS
    if unknown:
        raise ValueError(f"unknown units declared: {sorted(unknown)}")

    criteria: list[Criterion] = []
    seen: set[str] = set()
    for raw in data["criteria"]:
        for key in ("id", "title", "unit", "evidence"):
            if key not in raw:
                raise ValueError(f"criterion is missing field {key}")
        cid = raw["id"]
        if cid in seen:
            raise ValueError(f"duplicate criterion id: {cid}")
        seen.add(cid)
        if raw["unit"] not in units:
            raise ValueError(f"criterion {cid}: unit {raw['unit']!r} is not declared in units")

        evidence = raw["evidence"]
        if not evidence:
            raise ValueError(f"criterion {cid}: evidence must not be empty")
        roles: set[str] = set()
        for item in evidence:
            role = item.get("role")
            if not role:
                raise ValueError(f"criterion {cid}: evidence item has no role")
            if role in roles:
                raise ValueError(f"criterion {cid}: duplicate role {role}")
            roles.add(role)
            doc_types = item.get("document_types", [])
            bad_types = set(doc_types) - KNOWN_DOC_TYPES
            if bad_types:
                raise ValueError(f"criterion {cid}/{role}: unknown document_types {sorted(bad_types)}")
            role_unit = item.get("unit", raw["unit"])
            if role_unit not in units:
                raise ValueError(f"criterion {cid}/{role}: unknown unit {role_unit!r}")
            item["unit"] = role_unit

        formula = raw.get("formula")
        if formula:
            expr = formula.get("expr", "")
            used = role_names(expr)
            if not used <= roles:
                raise ValueError(f"criterion {cid}: formula uses undeclared roles {sorted(used - roles)}")
            parse_expression(expr, roles)
            expected = formula.get("expected_unit")
            if expected not in units:
                raise ValueError(f"criterion {cid}: formula expected_unit {expected!r} is not declared")
            role_units = {item["role"]: item["unit"] for item in evidence}
            if expected == "ratio":
                if "/" not in expr:
                    raise ValueError(f"criterion {cid}: ratio formula must divide two values")
                ratio_units = set(role_units.values())
                if len(ratio_units) != 1:
                    raise ValueError(
                        f"criterion {cid}: ratio formula divides different units {sorted(ratio_units)}"
                    )
            else:
                mismatched = {u for u in role_units.values() if u != expected}
                if mismatched:
                    raise ValueError(
                        f"criterion {cid}: formula units {sorted(mismatched)} do not match {expected}"
                    )
            compare = formula.get("compare")
            if compare and compare.get("op") not in {">=", "<=", ">", "<", "==", "!="}:
                raise ValueError(f"criterion {cid}: unsupported compare op")

        rule = raw.get("rule")
        if rule:
            bind = rule.get("bind")
            if bind is None:
                if len(roles) != 1:
                    raise ValueError(f"criterion {cid}: rule needs bind when several roles exist")
                bind = next(iter(roles))
            if bind not in roles:
                raise ValueError(f"criterion {cid}: rule binds undeclared role {bind}")
            rule["bind"] = bind
            if rule.get("op") not in {">=", "<=", ">", "<", "==", "!="}:
                raise ValueError(f"criterion {cid}: unsupported rule op")
            if rule.get("expected_unit") not in units:
                raise ValueError(f"criterion {cid}: rule expected_unit is not declared")

        criteria.append(
            Criterion(
                id=cid,
                title=raw["title"],
                unit=raw["unit"],
                evidence=evidence,
                rule=rule,
                formula=formula,
            )
        )

    return CriteriaSet(
        criteria_set_id=data["criteria_set_id"],
        version=data["version"],
        case=data["case"],
        units=units,
        criteria=criteria,
    )
