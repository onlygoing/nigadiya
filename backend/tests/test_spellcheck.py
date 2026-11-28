"""Tests for the phase-2 spelling check and its metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app import spellcheck
from app.main import app


def test_issue_span_is_exact_and_original_text_is_untouched():
    text = "Просим соглосование договора до 10 числа."
    issues = spellcheck.find_issues(text, spellcheck.load_rules())

    assert len(issues) == 1
    issue = issues[0]
    assert issue["start"] == text.index("соглосование")
    assert issue["end"] == issue["start"] + len("соглосование")
    assert issue["original"] == "соглосование"
    assert issue["suggestion"] == "согласование"
    assert issue["kind"] == "spelling"
    assert "соглосование" in text


def test_case_is_preserved_in_the_suggestion():
    text = "Соглосование договора."
    issues = spellcheck.find_issues(text, spellcheck.load_rules())
    assert issues[0]["suggestion"] == "Согласование"


def test_uploaded_csv_rules_are_accepted():
    csv_text = (
        "wrong,suggestion,kind,source\n"
        "договор,контракт,spelling,uploaded\n"
    )
    rules = spellcheck.rules_from_payload({"csv": csv_text})
    issues = spellcheck.find_issues("Просим договор.", rules)
    assert issues[0]["suggestion"] == "контракт"


def test_builtin_evaluation_has_perfect_span_metrics():
    metrics = spellcheck.evaluate_builtin()

    assert metrics["letters"] == 140
    assert metrics["runs"] == 3
    assert metrics["tp"] > 0
    assert metrics["fp"] == 0
    assert metrics["fn"] == 0
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["f1"] == 1.0
    assert metrics["median_seconds_per_page"] >= 0
    assert len(metrics["runs_detail"]) == 3


def test_spellcheck_api_does_not_modify_text():
    client = TestClient(app)
    response = client.post(
        "/api/spellcheck",
        json={"text": "Просим опалта по счёту."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["text_unchanged"] is True
    assert body["issues"][0]["suggestion"] == "оплата"
    assert "Результаты сгенерированы ИИ" in body["disclaimer"]


def test_evaluation_api_contract():
    client = TestClient(app)
    response = client.get("/api/spellcheck/evaluation")
    assert response.status_code == 200
    body = response.json()
    assert set(("runs", "letters", "precision", "recall", "f1")).issubset(body)
    assert body["letters"] == 140
