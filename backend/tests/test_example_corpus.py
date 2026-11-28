"""Deterministic checks for comparison with ready-made examples."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from app import documents, example_corpus
from app.checks import DISCLAIMER, create_check
from app.criteria import parse_criteria
from app.models import Document

CRITERIA = {
    "criteria_set_id": "example-test",
    "version": "1.0",
    "case": "procurement-precheck",
    "units": ["RUB"],
    "criteria": [
        {
            "id": "C-01",
            "title": "Сумма контракта",
            "unit": "RUB",
            "evidence": [
                {"role": "amount", "document_types": ["contract"], "required": True}
            ],
            "rule": {
                "op": "<=",
                "threshold": 2000000,
                "expected_unit": "RUB",
                "bind": "amount",
            },
        }
    ],
}


def _zip_with_example(tmp_path: Path, amount: int) -> Path:
    archive = tmp_path / "examples.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("contract.txt", f"Сумма контракта {amount} руб.")
    return archive


def _documents(*amounts: int) -> list[Document]:
    return [
        Document(
            document_id=f"contract-{index}",
            document_type="contract",
            pages=[f"Сумма контракта {amount} руб."],
        )
        for index, amount in enumerate(amounts, start=1)
    ]


def test_example_value_difference_is_reported_with_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(
        example_corpus, "EXAMPLE_ZIP", _zip_with_example(tmp_path, 2000000)
    )
    criteria = parse_criteria(CRITERIA)
    report = example_corpus.compare_with_examples(_documents(1000000), criteria)

    assert report["status"] == "conflict"
    kinds = {item["kind"] for item in report["discrepancies"]}
    assert "different_from_example" in kinds
    discrepancy = next(
        item
        for item in report["discrepancies"]
        if item["kind"] == "different_from_example"
    )
    origins = {fact["origin"] for fact in discrepancy["sources"]}
    assert origins == {"uploaded", "example"}
    assert all(fact["source"]["fragment"] for fact in discrepancy["sources"])


def test_internal_conflict_is_reported_before_example_comparison(tmp_path, monkeypatch):
    monkeypatch.setattr(
        example_corpus, "EXAMPLE_ZIP", _zip_with_example(tmp_path, 1000000)
    )
    criteria = parse_criteria(CRITERIA)
    report = example_corpus.compare_with_examples(_documents(1000000, 1200000), criteria)

    kinds = {item["kind"] for item in report["discrepancies"]}
    assert "conflict_between_uploaded_documents" in kinds


def test_missing_fact_is_not_guessed(tmp_path, monkeypatch):
    monkeypatch.setattr(
        example_corpus, "EXAMPLE_ZIP", _zip_with_example(tmp_path, 1000000)
    )
    criteria = parse_criteria(CRITERIA)
    report = example_corpus.compare_with_examples(
        [Document("contract-1", "contract", ["Предмет: поставка."])], criteria
    )

    kinds = {item["kind"] for item in report["discrepancies"]}
    assert "missing_in_uploaded_package" in kinds


def test_all_discrepancy_kinds_are_collected(tmp_path, monkeypatch):
    archive = tmp_path / "examples.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("a.txt", "Сумма 2000000 руб.")
        handle.writestr("b.txt", "Сумма 3000000 руб.")
        handle.writestr("c.txt", "Предмет: поставка.")
    monkeypatch.setattr(example_corpus, "EXAMPLE_ZIP", archive)

    criteria = parse_criteria(
        {
            "criteria_set_id": "example-test",
            "version": "1.0",
            "case": "procurement-precheck",
            "units": ["RUB", "day"],
            "criteria": [
                {
                    "id": "C-01",
                    "title": "Сумма",
                    "unit": "RUB",
                    "evidence": [
                        {"role": "amount", "document_types": ["contract"]}
                    ],
                },
                {
                    "id": "C-02",
                    "title": "Срок",
                    "unit": "day",
                    "evidence": [
                        {"role": "term", "document_types": ["protocol"]}
                    ],
                },
            ],
        }
    )
    uploaded = [
        Document("contract-1", "contract", ["Сумма 1000000 руб."]),
        Document("contract-2", "contract", ["Сумма 1200000 руб."]),
        Document("protocol-1", "protocol", ["Предмет: поставка."]),
    ]
    report = example_corpus.compare_with_examples(uploaded, criteria)

    kinds = {item["kind"] for item in report["discrepancies"]}
    assert kinds == {
        "conflict_between_uploaded_documents",
        "missing_in_uploaded_package",
        "different_from_example",
        "missing_in_example",
    }
    assert report["examples_count"] == 3


def test_russian_file_names_are_typed() -> None:
    assert documents.infer_document_type("Контракт.docx") == "contract"
    assert documents.infer_document_type("ТЗ.txt") == "protocol"


def test_check_result_contains_example_comparison(tmp_path, monkeypatch):
    monkeypatch.setenv("PRECHECK_MODEL_MODE", "global")
    monkeypatch.delenv("PRECHECK_MODEL_API_KEY", raising=False)
    monkeypatch.delenv("PRECHECK_GLOBAL_API_KEY", raising=False)
    monkeypatch.setattr(
        example_corpus, "EXAMPLE_ZIP", _zip_with_example(tmp_path, 2000000)
    )
    result = create_check(
        [("contract.txt", b"\n".join(line.encode() for line in ["=== PAGE 1", "Сумма контракта 1000000 руб."]))],
        json.dumps(CRITERIA).encode("utf-8"),
    )

    assert result["status"] == "completed"
    assert result["example_comparison"] is not None
    assert result["example_comparison"]["status"] == "conflict"
    assert result["disclaimer"] == DISCLAIMER


def test_example_files_are_reopenable_while_reading(tmp_path, monkeypatch):
    archive = _zip_with_example(tmp_path, 1000000)
    seen: list[Path] = []
    original = documents._read_text

    def spy(path: Path) -> str:
        seen.append(path)
        with path.open("rb") as handle:
            handle.read(1)
        return original(path)

    monkeypatch.setattr(documents, "_read_text", spy)
    examples = example_corpus.load_examples(archive)
    assert examples
    assert len(seen) >= 1
