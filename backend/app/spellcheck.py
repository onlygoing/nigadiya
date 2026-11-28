"""Deterministic spelling assistance for official business letters.

The original text is never changed. Each issue points at the exact span and
carries the reference table entry that produced the suggestion. Evaluation
compares spans against the labelled synthetic set and reports recall,
precision, F1 and median time per page over three runs.
"""

from __future__ import annotations

import csv
import json
import re
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

RESOURCES = Path(__file__).resolve().parent.parent / "resources" / "spellcheck"
LETTERS_PATH = RESOURCES / "letters.jsonl"
TABLE_KINDS = {
    "spelling.json": "spelling",
    "toponyms.json": "toponym",
    "organisations.json": "organisation",
    "fio_positions.json": "fio_position",
}


@dataclass(frozen=True)
class Rule:
    """One replacement from a reference table."""

    wrong: str
    suggestion: str
    kind: str
    source: str


def load_rules(resources: Path = RESOURCES) -> list[Rule]:
    """Load the committed synthetic reference tables."""
    rules: list[Rule] = []
    for file_name, kind in TABLE_KINDS.items():
        path = resources / file_name
        entries = json.loads(path.read_text(encoding="utf-8"))
        for entry in entries:
            rules.append(
                Rule(
                    wrong=str(entry["wrong"]),
                    suggestion=str(entry["suggestion"]),
                    kind=str(entry.get("kind", kind)),
                    source=str(entry.get("source", file_name)),
                )
            )
    return rules


def rules_from_payload(tables: Any) -> list[Rule]:
    """Accept uploaded JSON entries or a CSV string from the UI/API."""
    entries: list[dict[str, Any]] = []
    if isinstance(tables, dict):
        if "csv" in tables:
            entries = list(csv.DictReader(str(tables["csv"]).splitlines()))
        else:
            entries = [item for item in tables.get("entries", []) if isinstance(item, dict)]
    elif isinstance(tables, list):
        entries = [item for item in tables if isinstance(item, dict)]

    rules: list[Rule] = []
    for entry in entries:
        wrong = str(entry.get("wrong", "")).strip()
        suggestion = str(entry.get("suggestion", "")).strip()
        if not wrong or not suggestion:
            continue
        rules.append(
            Rule(
                wrong=wrong,
                suggestion=suggestion,
                kind=str(entry.get("kind", "spelling")),
                source=str(entry.get("source", "uploaded table")),
            )
        )
    return rules


def _preserve_case(original: str, suggestion: str) -> str:
    if original[:1].isupper():
        return suggestion[:1].upper() + suggestion[1:]
    return suggestion


def find_issues(text: str, rules: Iterable[Rule]) -> list[dict[str, Any]]:
    """Return exact issue spans; never modify the supplied text."""
    found: list[dict[str, Any]] = []
    for rule in rules:
        if not rule.wrong:
            continue
        pattern = re.compile(r"\b" + re.escape(rule.wrong) + r"\b", re.IGNORECASE)
        for match in pattern.finditer(text):
            found.append(
                {
                    "start": match.start(),
                    "end": match.end(),
                    "original": match.group(0),
                    "suggestion": _preserve_case(match.group(0), rule.suggestion),
                    "kind": rule.kind,
                    "source": rule.source,
                }
            )
    found.sort(key=lambda item: (item["start"], -(item["end"] - item["start"])))
    result: list[dict[str, Any]] = []
    for item in found:
        if any(
            item["start"] < previous["end"] and previous["start"] < item["end"]
            for previous in result
        ):
            continue
        result.append(item)
    return result


def load_letters(path: Path = LETTERS_PATH) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def evaluate(
    letters: list[dict[str, Any]], rules: Iterable[Rule], runs: int = 3
) -> dict[str, Any]:
    """Compute span-level precision/recall/F1 and median seconds per page."""
    rules = list(rules)
    true_positive = 0
    false_positive = 0
    false_negative = 0
    page_times: list[float] = []
    run_details: list[dict[str, Any]] = []

    for _run in range(runs):
        started = time.perf_counter()
        run_tp = run_fp = run_fn = 0
        for letter in letters:
            issues = find_issues(str(letter["text"]), rules)
            actual = {
                (item["start"], item["end"], item["kind"]) for item in issues
            }
            expected = {
                (item["start"], item["end"], item["kind"])
                for item in letter.get("expected", [])
            }
            matched = actual & expected
            run_tp += len(matched)
            run_fp += len(actual - matched)
            run_fn += len(expected - matched)
        elapsed = time.perf_counter() - started
        pages = sum(int(letter.get("pages", 1)) for letter in letters) or 1
        page_times.append(elapsed / pages)
        run_details.append(
            {
                "tp": run_tp,
                "fp": run_fp,
                "fn": run_fn,
                "seconds_per_page": page_times[-1],
            }
        )
        true_positive += run_tp
        false_positive += run_fp
        false_negative += run_fn

    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else 0.0
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )
    return {
        "runs": runs,
        "letters": len(letters),
        "tp": true_positive,
        "fp": false_positive,
        "fn": false_negative,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "median_seconds_per_page": statistics.median(page_times),
        "runs_detail": run_details,
    }


def evaluate_builtin() -> dict[str, Any]:
    return evaluate(load_letters(), load_rules())


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Spelling check utilities")
    parser.add_argument(
        "command", choices=["evaluate", "check"], nargs="?", default="evaluate"
    )
    parser.add_argument("text", nargs="?")
    args = parser.parse_args()
    if args.command == "check":
        if not args.text:
            parser.error("check requires text")
        for issue in find_issues(args.text, load_rules()):
            print(f"{issue['start']}-{issue['end']} {issue['kind']}: {issue['suggestion']}")
    else:
        metrics = evaluate_builtin()
        print(
            f"precision={metrics['precision']:.3f} recall={metrics['recall']:.3f} "
            f"f1={metrics['f1']:.3f} "
            f"median={metrics['median_seconds_per_page']:.6f}s/page"
        )


if __name__ == "__main__":
    main()
