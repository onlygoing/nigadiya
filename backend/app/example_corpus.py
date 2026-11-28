"""Compare an uploaded package with ready-made contract examples.

Every comparison keeps both sources. The module never decides which value is
correct: it only reports equal, different or missing values with citations.
"""

from __future__ import annotations

import tempfile
import zipfile
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import documents
from .extraction import distinct_values, extract_facts
from .models import CriteriaSet, Document, Fact

RESOURCES_DIR = Path(__file__).resolve().parent.parent / "resources"
EXAMPLE_ZIP = RESOURCES_DIR / "examples" / "contracts.zip"
SUPPORTED_SUFFIXES = {".txt", ".md", ".docx", ".xlsx", ".pdf", ".html", ".htm", ".xml"}
MAX_FILES = 8
MAX_PAGES = 8
DISCLAIMER = (
    "Сравнение с готовыми примерами носит справочный характер. "
    "Пример не является нормативным документом и не заменяет проверку исходного комплекта."
)


def _fact_dict(fact: Fact, origin: str) -> dict[str, Any]:
    return {
        "origin": origin,
        "role": fact.role,
        "value": fact.value,
        "unit": fact.unit,
        "source": {
            "document_id": fact.source.document_id,
            "document_type": fact.source.document_type,
            "page": fact.source.page,
            "fragment": fact.source.fragment,
        },
    }


def _values(facts: list[Fact]) -> list[float]:
    return distinct_values(facts)


def load_examples(
    zip_path: Path = EXAMPLE_ZIP,
    max_files: int = MAX_FILES,
    max_pages: int = MAX_PAGES,
) -> list[Document]:
    """Read a bounded number of examples from the ZIP archive."""
    if not zip_path.exists():
        raise FileNotFoundError(f"example archive not found: {zip_path}")
    result: list[Document] = []
    with zipfile.ZipFile(zip_path) as archive:
        names = sorted(
            name
            for name in archive.namelist()
            if not name.endswith("/") and Path(name).suffix.lower() in SUPPORTED_SUFFIXES
        )
        for name in names[:max_files]:
            suffix = Path(name).suffix.lower()
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / f"example{suffix}"
                path.write_bytes(archive.read(name))
                pages = documents.split_pages(documents._read_text(path))
            if not pages:
                continue
            result.append(
                Document(
                    document_id=f"example:{name}",
                    document_type=documents.infer_document_type(name),
                    pages=pages[:max_pages],
                )
            )
    return result


@lru_cache(maxsize=4)
def load_examples_cached(zip_path: str = str(EXAMPLE_ZIP)) -> tuple[Document, ...]:
    """Cache parsed examples; the archive is immutable during a run."""
    return tuple(load_examples(Path(zip_path)))


def compare_with_examples(
    uploaded: list[Document],
    criteria: CriteriaSet | None = None,
    examples: list[Document] | None = None,
) -> dict[str, Any]:
    """Report conflicts inside the package and differences from every example.

    Args:
        uploaded: Documents supplied by the user.
        criteria: Parsed criteria; defines the roles and units to compare.
        examples: Ready-made documents; loaded from the archive when omitted.

    Returns:
        A serializable report with per-role observations and discrepancies.
    """
    if not uploaded:
        return {"status": "empty", "discrepancies": [], "observations": [], "disclaimer": DISCLAIMER}
    if criteria is None or not criteria.criteria:
        return {
            "status": "no_criteria",
            "discrepancies": [],
            "observations": [],
            "disclaimer": DISCLAIMER,
        }

    sample_examples = (
        list(examples)
        if examples is not None
        else list(load_examples_cached(str(EXAMPLE_ZIP)))
    )
    observations: list[dict[str, Any]] = []
    discrepancies: list[dict[str, Any]] = []

    for criterion in criteria.criteria:
        # Example file names do not follow the uploaded-package naming rules,
        # so their inferred document_type must not filter out facts.
        example_criterion = deepcopy(criterion)
        for item in example_criterion.evidence:
            item["document_types"] = []
        for evidence in criterion.evidence:
            role = evidence["role"]
            uploaded_facts = extract_facts(criterion, uploaded).get(role, [])
            values = _values(uploaded_facts)
            observation = {
                "criterion_id": criterion.id,
                "title": criterion.title,
                "role": role,
                "unit": evidence.get("unit", criterion.unit),
                "uploaded_values": values,
                "uploaded_facts": [_fact_dict(f, "uploaded") for f in uploaded_facts[:8]],
                "status": (
                    "missing"
                    if not values
                    else "conflict"
                    if len(values) > 1
                    else "consistent"
                ),
                "examples": [],
            }
            observations.append(observation)

            if not values:
                discrepancies.append(
                    {
                        "kind": "missing_in_uploaded_package",
                        "criterion_id": criterion.id,
                        "title": criterion.title,
                        "role": role,
                        "detail": "Факт не найден ни в одном загруженном документе.",
                        "sources": [],
                    }
                )
            elif len(values) > 1:
                discrepancies.append(
                    {
                        "kind": "conflict_between_uploaded_documents",
                        "criterion_id": criterion.id,
                        "title": criterion.title,
                        "role": role,
                        "detail": "В загруженных документах указаны разные значения.",
                        "sources": [_fact_dict(f, "uploaded") for f in uploaded_facts[:8]],
                    }
                )

            for example in sample_examples:
                example_facts = extract_facts(example_criterion, [example]).get(role, [])
                example_values = _values(example_facts)
                example_info = {
                    "document_id": example.document_id,
                    "values": example_values,
                    "facts": [_fact_dict(f, "example") for f in example_facts[:4]],
                    "status": (
                        "missing"
                        if not example_values
                        else "match"
                        if {round(value, 6) for value in example_values}
                        == {round(value, 6) for value in values}
                        else "different"
                    ),
                }
                observation["examples"].append(example_info)
                if values and example_values and example_info["status"] == "different":
                    discrepancies.append(
                        {
                            "kind": "different_from_example",
                            "criterion_id": criterion.id,
                            "title": criterion.title,
                            "role": role,
                            "detail": (
                                f"Значение в примере {example.document_id} "
                                f"отличается от значений в загруженных документах."
                            ),
                            "sources": (
                                [_fact_dict(f, "uploaded") for f in uploaded_facts[:4]]
                                + [_fact_dict(f, "example") for f in example_facts[:4]]
                            ),
                        }
                    )
                elif values and not example_values:
                    discrepancies.append(
                        {
                            "kind": "missing_in_example",
                            "criterion_id": criterion.id,
                            "title": criterion.title,
                            "role": role,
                            "detail": (
                                f"В примере {example.document_id} нет подтверждения "
                                f"роли {role}, хотя в загруженных документах оно есть."
                            ),
                            "sources": [
                                _fact_dict(f, "uploaded") for f in uploaded_facts[:4]
                            ],
                        }
                    )

    blocking = [
        item
        for item in discrepancies
        if item["kind"] != "missing_in_example"
    ]
    status = "conflict" if blocking else "checked"
    return {
        "status": status,
        "archive": str(EXAMPLE_ZIP),
        "examples_count": len(sample_examples),
        "observations": observations,
        "discrepancies": discrepancies,
        "disclaimer": DISCLAIMER,
    }


def _cli(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["list", "compare"])
    parser.add_argument("--criteria", help="path to criteria JSON for compare")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args(argv)

    examples = load_examples()
    if args.command == "list":
        for example in examples:
            print(f"{example.document_id}\t{example.document_type}\t{len(example.pages)} pages")
        return

    from .criteria import load_criteria

    if len(args.files) == 1 and Path(args.files[0]).is_dir():
        documents_list = documents.load_documents(args.files[0])
    else:
        documents_list = []
        for index, name in enumerate(args.files, start=1):
            path = Path(name)
            pages = documents.split_pages(documents._read_text(path))
            documents_list.append(
                Document(
                    document_id=f"uploaded-{index}:{path.name}",
                    document_type=documents.infer_document_type(path.name),
                    pages=pages,
                )
            )
    criteria = load_criteria(args.criteria) if getattr(args, "criteria", None) else None
    report = compare_with_examples(documents_list, criteria, examples)
    print(report["status"])
    for item in report["discrepancies"]:
        print(f"{item['kind']}: {item['criterion_id']}/{item['role']}")


if __name__ == "__main__":
    _cli()
