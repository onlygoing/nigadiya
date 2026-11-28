"""Optional practice analogs from other procurements.

An analog is context only: it is never a verdict about the current application.
The bundled list is empty until verified ЕИС examples are supplied.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Iterable

from .findings import Finding

ANALOGS_PATH = Path(__file__).resolve().parents[1] / "data" / "analogs.json"

NOTE = (
    "Пример практики по другой закупке; не является решением по текущей заявке."
)


def load_analogs(path: str | Path | None = None) -> list[dict[str, Any]]:
    target = Path(path) if path is not None else ANALOGS_PATH
    if not target.exists():
        return []
    items = json.loads(target.read_text(encoding="utf-8"))
    return items if isinstance(items, list) else []


def attach_analogs(
    findings: Iterable[Finding],
    analogs: list[dict[str, Any]] | None = None,
    path: str | Path | None = None,
) -> list[Finding]:
    items = analogs if analogs is not None else load_analogs(path)
    attached: list[Finding] = []
    for finding in findings:
        haystack = " ".join(
            (
                finding.fragment,
                finding.what_is_wrong,
                finding.why_it_matters,
                finding.suggested_fix,
            )
        ).casefold()
        match = next(
            (
                analog
                for analog in items
                if any(str(word).casefold() in haystack for word in analog.get("keywords", []))
            ),
            None,
        )
        if match is None:
            attached.append(finding)
            continue
        analog = dict(match)
        analog["note"] = NOTE
        attached.append(replace(finding, analog=analog))
    return attached
