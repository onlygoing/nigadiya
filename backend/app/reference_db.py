"""SQLite reference data for exact comparison of procurement packages.

The operational database (``storage.py``) keeps check results. This module keeps
synthetic reference profiles: expected values with an operator and tolerance.
Every comparison uses facts extracted from the uploaded documents, so every
observed value carries a document, page and fragment. No value is invented.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .criteria import parse_criteria
from .db import open_db
from .extraction import distinct_values, extract_facts
from .models import CriteriaSet, Criterion, Document, SourceRef

SOURCE_PATH = Path(__file__).resolve().parent.parent / "reference-sets.json"


def db_path() -> Path:
    """Path to the reference database; separate from the check-results database."""
    return Path(os.getenv("PRECHECK_REFERENCE_DB_PATH", "data/reference.sqlite3"))


def init_db() -> None:
    """Create the schema without touching existing rows."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open_db(path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS reference_sets (
                criteria_set_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_criteria TEXT NOT NULL,
                version TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS reference_checks (
                criteria_set_id TEXT NOT NULL,
                criterion_id TEXT NOT NULL,
                role TEXT NOT NULL,
                op TEXT NOT NULL,
                expected REAL NOT NULL,
                tolerance REAL NOT NULL DEFAULT 0,
                note TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (criteria_set_id, criterion_id, role),
                FOREIGN KEY (criteria_set_id)
                    REFERENCES reference_sets(criteria_set_id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_reference_checks_set
                ON reference_checks (criteria_set_id, criterion_id);
            """
        )


def seed() -> int:
    """Idempotently load the committed JSON source into SQLite."""
    init_db()
    payload = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    count = 0
    with open_db(db_path()) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        for profile in payload["profiles"]:
            count += len(profile["checks"])
            connection.execute(
                """
                INSERT INTO reference_sets
                    (criteria_set_id, title, source_criteria, version, note)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(criteria_set_id) DO UPDATE SET
                    title = excluded.title,
                    source_criteria = excluded.source_criteria,
                    version = excluded.version,
                    note = excluded.note
                """,
                (
                    profile["criteria_set_id"],
                    profile["title"],
                    profile["source_criteria"],
                    payload["version"],
                    payload.get("note", ""),
                ),
            )
            for check in profile["checks"]:
                connection.execute(
                    """
                    INSERT INTO reference_checks
                        (criteria_set_id, criterion_id, role, op, expected,
                         tolerance, note)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(criteria_set_id, criterion_id, role) DO UPDATE SET
                        op = excluded.op,
                        expected = excluded.expected,
                        tolerance = excluded.tolerance,
                        note = excluded.note
                    """,
                    (
                        profile["criteria_set_id"],
                        check["criterion_id"],
                        check["role"],
                        check["op"],
                        float(check["expected"]),
                        float(check.get("tolerance", 0)),
                        check.get("note", ""),
                    ),
                )
    return count


def _ensure_seeded() -> None:
    init_db()
    with open_db(db_path()) as connection:
        row = connection.execute("SELECT COUNT(*) FROM reference_sets").fetchone()
    if not row or not row[0]:
        seed()


def list_profiles() -> list[dict[str, Any]]:
    _ensure_seeded()
    with open_db(db_path()) as connection:
        rows = connection.execute(
            """
            SELECT s.criteria_set_id, s.title, s.source_criteria,
                   COUNT(c.criterion_id) AS check_count
            FROM reference_sets AS s
            LEFT JOIN reference_checks AS c
                ON c.criteria_set_id = s.criteria_set_id
            GROUP BY s.criteria_set_id
            ORDER BY s.criteria_set_id
            """
        ).fetchall()
    return [
        {
            "criteria_set_id": row[0],
            "title": row[1],
            "source_criteria": row[2],
            "check_count": row[3],
        }
        for row in rows
    ]


def get_profile(criteria_set_id: str | None) -> dict[str, Any] | None:
    """Return a reference profile, or None when no reference exists."""
    if not criteria_set_id:
        return None
    _ensure_seeded()
    with open_db(db_path()) as connection:
        profile_row = connection.execute(
            """
            SELECT criteria_set_id, title, source_criteria, note
            FROM reference_sets WHERE criteria_set_id = ?
            """,
            (criteria_set_id,),
        ).fetchone()
        if profile_row is None:
            return None
        check_rows = connection.execute(
            """
            SELECT criterion_id, role, op, expected, tolerance, note
            FROM reference_checks
            WHERE criteria_set_id = ?
            ORDER BY criterion_id, role
            """,
            (criteria_set_id,),
        ).fetchall()
    return {
        "criteria_set_id": profile_row[0],
        "title": profile_row[1],
        "source_criteria": profile_row[2],
        "note": profile_row[3],
        "checks": [
            {
                "criterion_id": row[0],
                "role": row[1],
                "op": row[2],
                "expected": row[3],
                "tolerance": row[4],
                "note": row[5],
            }
            for row in check_rows
        ],
    }


def save_profile(profile: dict[str, Any]) -> int:
    """Upsert a profile without deleting rows from other profiles."""
    init_db()
    with open_db(db_path()) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            """
            INSERT INTO reference_sets
                (criteria_set_id, title, source_criteria, version, note)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(criteria_set_id) DO UPDATE SET
                title = excluded.title,
                source_criteria = excluded.source_criteria,
                version = excluded.version,
                note = excluded.note
            """,
            (
                profile["criteria_set_id"],
                profile.get("title", profile["criteria_set_id"]),
                profile.get("source_criteria", "derived"),
                str(profile.get("version", "1.0")),
                profile.get("note", ""),
            ),
        )
        for check in profile["checks"]:
            connection.execute(
                """
                INSERT INTO reference_checks
                    (criteria_set_id, criterion_id, role, op, expected,
                     tolerance, note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(criteria_set_id, criterion_id, role) DO UPDATE SET
                    op = excluded.op,
                    expected = excluded.expected,
                    tolerance = excluded.tolerance,
                    note = excluded.note
                """,
                (
                    profile["criteria_set_id"],
                    check["criterion_id"],
                    check["role"],
                    check["op"],
                    float(check["expected"]),
                    float(check.get("tolerance", 0)),
                    check.get("note", ""),
                ),
            )
    return len(profile["checks"])


def derive_profile(criteria: dict[str, Any]) -> dict[str, Any] | None:
    """Build a reference profile from criteria rules when no seed exists."""
    criteria_set_id = criteria.get("criteria_set_id")
    if not criteria_set_id:
        return None
    checks: list[dict[str, Any]] = []
    for criterion in criteria.get("criteria", []):
        rule = criterion.get("rule")
        if not isinstance(rule, dict):
            continue
        role = rule.get("bind")
        op = rule.get("op")
        if not role or op not in {"==", "!=", "<=", ">=", "<", ">"}:
            continue
        evidence = next(
            (
                item
                for item in criterion.get("evidence", [])
                if isinstance(item, dict) and item.get("role") == role
            ),
            None,
        )
        if evidence is None or "threshold" not in rule:
            continue
        checks.append(
            {
                "criterion_id": criterion["id"],
                "role": role,
                "op": op,
                "expected": float(rule["threshold"]),
                "tolerance": 0,
                "note": "Derived from the uploaded criteria rule.",
            }
        )
    if not checks:
        return None
    return {
        "criteria_set_id": criteria_set_id,
        "title": str(criteria.get("case", criteria_set_id)),
        "source_criteria": "derived-from-uploaded-criteria",
        "version": str(criteria.get("version", "1.0")),
        "note": "Derived from criteria rules; not a regulatory reference.",
        "checks": checks,
    }


def ensure_profile(criteria: dict[str, Any]) -> dict[str, Any] | None:
    """Return an existing profile or derive and persist one from criteria."""
    criteria_set_id = criteria.get("criteria_set_id")
    profile = get_profile(criteria_set_id)
    if profile is not None:
        return profile
    derived = derive_profile(criteria)
    if derived is not None:
        save_profile(derived)
    return derived


def _source_dict(source: SourceRef) -> dict[str, Any]:
    return {
        "document_id": source.document_id,
        "document_type": source.document_type,
        "page": source.page,
        "fragment": source.fragment,
    }


def _compare_value(op: str, observed: float, expected: float, tolerance: float) -> bool:
    if op == "==":
        return abs(observed - expected) <= tolerance
    if op == "!=":
        return abs(observed - expected) > tolerance
    if op == "<=":
        return observed <= expected + tolerance
    if op == ">=":
        return observed >= expected - tolerance
    if op == "<":
        return observed < expected + tolerance
    if op == ">":
        return observed > expected - tolerance
    raise ValueError(f"unsupported reference operator: {op}")


def compare(
    criteria_set: CriteriaSet,
    documents: list[Document],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Compare extracted facts against the reference profile.

    Conflicting values are reported as ``conflict`` instead of silently
    choosing one. A missing fact stays ``missing``. No verdict is produced.
    """
    criteria = {criterion.id: criterion for criterion in criteria_set.criteria}
    results: list[dict[str, Any]] = []

    for expected in profile["checks"]:
        criterion: Criterion | None = criteria.get(expected["criterion_id"])
        sources: list[dict[str, Any]] = []
        values: list[float] = []
        status = "no_reference"

        if criterion is None:
            status = "no_criterion"
        else:
            evidence = next(
                (item for item in criterion.evidence if item["role"] == expected["role"]),
                None,
            )
            if evidence is None:
                status = "no_role"
            else:
                single = Criterion(
                    id=criterion.id,
                    title=criterion.title,
                    unit=evidence.get("unit", criterion.unit),
                    evidence=[evidence],
                )
                facts = extract_facts(single, documents).get(expected["role"], [])
                values = distinct_values(facts)
                sources = [_source_dict(fact.source) for fact in facts]
                if not values:
                    status = "missing"
                elif len(values) > 1:
                    status = "conflict"
                else:
                    op = expected["op"]
                    status = (
                        "match"
                        if _compare_value(
                            op,
                            values[0],
                            float(expected["expected"]),
                            float(expected.get("tolerance", 0)),
                        )
                        else "mismatch"
                    )

        results.append(
            {
                "criterion_id": expected["criterion_id"],
                "role": expected["role"],
                "op": expected["op"],
                "expected": expected["expected"],
                "tolerance": expected.get("tolerance", 0),
                "observed": values[0] if len(values) == 1 else None,
                "observed_values": values,
                "status": status,
                "sources": sources,
                "note": expected.get("note", ""),
            }
        )

    counts: dict[str, int] = {}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    overall = (
        "match"
        if counts and set(counts) <= {"match"}
        else "conflict" if counts.get("conflict") else "checked"
    )
    return {
        "criteria_set_id": profile["criteria_set_id"],
        "title": profile["title"],
        "source_criteria": profile["source_criteria"],
        "status": overall,
        "summary": counts,
        "checks": results,
    }


def compare_check(criteria: dict[str, Any], documents: list[Document]) -> dict[str, Any] | None:
    """Convenience wrapper used by the check lifecycle."""
    criteria_set = parse_criteria(criteria)
    profile = ensure_profile(criteria)
    if profile is None:
        return None
    return compare(criteria_set, documents, profile)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="SQLite reference profiles")
    parser.add_argument(
        "command", choices=["init", "list", "show", "from-criteria"]
    )
    parser.add_argument("criteria_set_id", nargs="?")
    args = parser.parse_args()
    if args.command == "init":
        print(f"Seeded {seed()} reference checks into {db_path()}")
    elif args.command == "list":
        for item in list_profiles():
            print(f"{item['criteria_set_id']}: {item['check_count']} checks — {item['title']}")
    elif args.command == "from-criteria":
        if not args.criteria_set_id:
            parser.error("from-criteria requires a path to a criteria file")
        from .criteria import parse_criteria_data

        criteria = parse_criteria_data(
            Path(args.criteria_set_id).read_text(encoding="utf-8-sig")
        )
        derived = ensure_profile(criteria)
        print(
            f"Stored {len(derived['checks']) if derived else 0} derived checks "
            f"from {args.criteria_set_id}"
        )
    else:
        if not args.criteria_set_id:
            parser.error("show requires criteria_set_id")
        profile = get_profile(args.criteria_set_id)
        print(json.dumps(profile, ensure_ascii=False, indent=2) if profile else "not found")


if __name__ == "__main__":
    main()
