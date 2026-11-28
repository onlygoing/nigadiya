"""Analogs are practice examples, never a decision about the current case."""

from __future__ import annotations

import json

from app.findings import Finding, FindingSource


def _finding(text: str) -> Finding:
    return Finding(
        id="F-01",
        kind="contradiction",
        fragment=text,
        what_is_wrong="different terms",
        why_it_matters="deadline differs",
        suggested_fix="unify the term",
        sources=[
            FindingSource(
                file_name="contract.txt",
                document_id="contract",
                document_type="contract",
                page=1,
                quote=text,
            )
        ],
    )


def test_analog_attached_by_keyword_and_marked_as_practice(tmp_path, monkeypatch):
    import app.analogs as analogs

    path = tmp_path / "analogs.json"
    path.write_text(
        json.dumps(
            [
                {
                    "keywords": ["срок"],
                    "title": "Пример из практики",
                    "url": "https://example.org/practice",
                    "question": "Вопрос участника",
                    "answer": "Ответ заказчика",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(analogs, "ANALOGS_PATH", path, raising=False)

    result = analogs.attach_analogs([_finding("Срок поставки: 10 рабочих дней")])
    assert result[0].analog is not None
    assert result[0].analog["url"] == "https://example.org/practice"
    assert "практик" in result[0].analog["note"].lower()


def test_no_analog_when_list_is_empty(tmp_path, monkeypatch):
    import app.analogs as analogs

    path = tmp_path / "analogs.json"
    path.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(analogs, "ANALOGS_PATH", path, raising=False)

    result = analogs.attach_analogs([_finding("Срок поставки: 10 рабочих дней")])
    assert result[0].analog is None
