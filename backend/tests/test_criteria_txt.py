"""Tests for the human-readable criteria format."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.criteria import load_criteria, parse_criteria_data
from app.criteria_txt import parse_criteria_txt

ROOT = Path(__file__).resolve().parent.parent
TXT = ROOT / "data" / "examples" / "criteria-demo-01.txt"
JSON_PATH = ROOT / "data" / "examples" / "criteria-demo-01.json"


def _without_titles(data: dict) -> dict:
    return {
        **data,
        "criteria": [
            {key: value for key, value in item.items() if key != "title"}
            for item in data["criteria"]
        ],
    }


def test_txt_matches_json_except_titles():
    txt_data = parse_criteria_data(TXT.read_text(encoding="utf-8"))
    json_data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    assert _without_titles(txt_data) == _without_titles(json_data)


def test_load_criteria_accepts_txt_and_json():
    txt = load_criteria(TXT)
    json_set = load_criteria(JSON_PATH)
    normalize = lambda value: replace(
        value,
        criteria=[replace(item, title=item.id) for item in value.criteria],
    )
    assert normalize(txt) == normalize(json_set)


def test_numbers_with_spaces_and_comma():
    text = """\
набор: demo
версия: 1.0
кейс: test
единицы: RUB, ratio
критерий A: Сумма
  единица: RUB
  факт amount: договор; обязательно
  правило: amount <= 1 500 000,5 RUB
критерий B: Доля
  единица: ratio
  факт confirmed_lines: акт; ключ Подтверждено
  факт total_lines: акт; ключ Всего
  формула: confirmed_lines / total_lines >= 0,95 ratio
"""
    data = parse_criteria_txt(text)
    assert data["criteria"][0]["rule"]["threshold"] == 1500000.5
    assert data["criteria"][1]["formula"]["compare"]["threshold"] == 0.95


def test_unknown_document_type_reports_line_number():
    text = """\
набор: demo
версия: 1.0
кейс: test
единицы: RUB
критерий A: Сумма
  единица: RUB
  факт amount: неизвестный тип
"""
    with pytest.raises(ValueError, match="строка 7"):
        parse_criteria_txt(text)


def test_api_accepts_txt_criteria_file():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    files = [
        ("files", ("contract.txt", b"--- page 1 ---\namount 1000000 RUB", "text/plain"))
    ]
    response = client.post("/api/checks", files=files)
    assert response.status_code == 200
    assert response.json()["criteria_set_id"] is None

    response = client.post(
        "/api/checks",
        files=files + [("criteria", ("criteria.txt", TXT.read_bytes(), "text/plain"))],
    )
    assert response.status_code == 200
    assert response.json()["criteria_set_id"] == "criteria-demo-01"
