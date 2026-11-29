"""Parse human-readable TXT criteria into the JSON-shaped criteria dict."""

from __future__ import annotations

import re
from typing import Any

DOC_TYPE_ALIASES = {
    "договор": "contract",
    "контракт": "contract",
    "акт": "act",
    "протокол": "protocol",
    "счёт": "invoice",
    "счет": "invoice",
    "накладная": "waybill",
    "техзадание": "protocol",
    "тз": "protocol",
    "другой": "other",
    "contract": "contract",
    "act": "act",
    "protocol": "protocol",
    "invoice": "invoice",
    "waybill": "waybill",
    "other": "other",
}
KNOWN_UNITS = {"RUB", "pcs", "day", "count", "ratio"}
OPERATORS = ("<=", ">=", "==", "!=", "<", ">")
RULE_RE = re.compile(
    r"^(?P<role>[A-Za-z_][A-Za-z0-9_]*)\s*"
    r"(?P<op><=|>=|==|!=|<|>)\s*"
    r"(?P<value>[-0-9\s,\.]+?)\s+"
    r"(?P<unit>[A-Za-z_]+)$"
)
FORMULA_RE = re.compile(
    r"^(?P<expr>.+?)\s*"
    r"(?P<op><=|>=|==|!=|<|>)\s*"
    r"(?P<value>[-0-9\s,\.]+?)\s+"
    r"(?P<unit>[A-Za-z_]+)$"
)


def _error(line_no: int, message: str) -> ValueError:
    return ValueError(f"строка {line_no}: {message}")


def _number(token: str, line_no: int) -> float | int:
    cleaned = token.replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        if re.fullmatch(r"-?\d+", cleaned):
            return int(cleaned)
        return float(cleaned)
    except ValueError as error:
        raise _error(line_no, f"не удалось прочитать число {token!r}") from error


def _document_types(part: str, line_no: int) -> list[str]:
    types: list[str] = []
    for raw in part.split(","):
        name = raw.strip().lower()
        if not name:
            continue
        if name not in DOC_TYPE_ALIASES:
            raise _error(line_no, f"неизвестный тип документа {raw.strip()!r}")
        value = DOC_TYPE_ALIASES[name]
        if value not in types:
            types.append(value)
    if not types:
        raise _error(line_no, "не указан тип документа")
    return types


def _fact(value: str, line_no: int) -> dict[str, Any]:
    parts = [item.strip() for item in value.split(";") if item.strip()]
    if not parts:
        raise _error(line_no, "пустое описание факта")
    match = re.match(r"^(?P<role>[A-Za-z_][A-Za-z0-9_]*)\s*:\s*(?P<rest>.*)$", parts[0])
    if not match:
        raise _error(line_no, "факт должен начинаться с роли, например: факт amount: договор")
    fact: dict[str, Any] = {
        "role": match.group("role"),
        "document_types": _document_types(match.group("rest"), line_no),
    }
    for modifier in parts[1:]:
        lowered = modifier.lower()
        if lowered in {"обязательно", "required"}:
            fact["required"] = True
        elif re.match(r"^единица\s+\S+$", lowered):
            fact["unit"] = _unit_name(modifier.split(None, 1)[1])
        elif re.match(r"^ключ(?:и)?\s+\S+$", lowered):
            fact["keywords"] = [modifier.split(None, 1)[1].strip()]
        elif re.match(r"^мин\.?\s*количество\s+\d+$", lowered):
            fact["min_count"] = int(re.search(r"\d+", lowered).group())
        else:
            raise _error(line_no, f"неизвестный модификатор факта {modifier!r}")
    return fact


def _unit_name(value: str) -> str:
    raw = value.strip()
    return "RUB" if raw.upper() == "RUB" else raw.lower()


def _unit(value: str, line_no: int) -> str:
    unit = _unit_name(value)
    if unit not in KNOWN_UNITS:
        raise _error(line_no, f"неизвестная единица {value.strip()!r}")
    return unit


def parse_criteria_txt(text: str) -> dict[str, Any]:
    """Convert human-readable criteria text to the JSON-shaped dict."""
    data: dict[str, Any] = {
        "criteria_set_id": None,
        "version": "1.0",
        "case": "",
        "units": [],
        "criteria": [],
    }
    current: dict[str, Any] | None = None

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise _error(line_no, "ожидается строка вида 'ключ: значение'")
        key, value = (part.strip() for part in line.split(":", 1))
        lowered = key.lower()

        if lowered.startswith(("критерий ", "criterion ")):
            cid = key.split(None, 1)[1].strip()
            current = {
                "id": cid,
                "title": value or cid,
                "unit": "",
                "evidence": [],
            }
            data["criteria"].append(current)
        elif lowered in {"набор", "criteria_set_id"}:
            data["criteria_set_id"] = value
        elif lowered in {"версия", "version"}:
            data["version"] = value
        elif lowered in {"кейс", "case"}:
            data["case"] = value
        elif lowered in {"единицы", "units"}:
            data["units"] = [
                _unit_name(item) for item in value.split(",") if item.strip()
            ]
        elif lowered in {"единица", "unit"}:
            if current is None:
                raise _error(line_no, "единица указана вне критерия")
            current["unit"] = _unit(value, line_no)
        elif lowered.startswith(("факт ", "fact ")):
            if current is None:
                raise _error(line_no, "факт указан вне критерия")
            role = key.split(None, 1)[1].strip()
            current["evidence"].append(_fact(f"{role}: {value}", line_no))
        elif lowered in {"факт", "fact"}:
            if current is None:
                raise _error(line_no, "факт указан вне критерия")
            current["evidence"].append(_fact(value, line_no))
        elif lowered in {"правило", "rule"}:
            if current is None:
                raise _error(line_no, "правило указано вне критерия")
            match = RULE_RE.match(value)
            if not match:
                raise _error(
                    line_no,
                    "правило должно иметь вид: роль <= 100 RUB",
                )
            current["rule"] = {
                "op": match.group("op"),
                "threshold": _number(match.group("value"), line_no),
                "expected_unit": _unit(match.group("unit"), line_no),
                "bind": match.group("role"),
            }
        elif lowered in {"формула", "formula"}:
            if current is None:
                raise _error(line_no, "формула указана вне критерия")
            match = FORMULA_RE.match(value)
            if not match:
                raise _error(
                    line_no,
                    "формула должна иметь вид: a / b >= 0,95 ratio",
                )
            current["formula"] = {
                "expr": re.sub(r"\s+", " ", match.group("expr")).strip(),
                "expected_unit": _unit(match.group("unit"), line_no),
                "compare": {
                    "op": match.group("op"),
                    "threshold": _number(match.group("value"), line_no),
                },
            }
        else:
            raise _error(line_no, f"неизвестный ключ {key!r}")

    if not data["criteria_set_id"]:
        raise ValueError("набор критериев должен содержать строку 'набор:'")
    if not data["units"]:
        raise ValueError("набор критериев должен объявлять единицы")
    return data
