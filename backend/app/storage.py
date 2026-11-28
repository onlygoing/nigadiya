"""SQLite persistence for checks.

The database is a local file. It stores check results and extracted pages,
never API keys or other secrets.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any


def db_path() -> Path:
    return Path(os.getenv("PRECHECK_DB_PATH", "data/precheck.sqlite3"))


def init_db() -> None:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS checks (
                check_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                result TEXT NOT NULL,
                pages TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


def save_check(result: dict[str, Any], pages: dict[str, Any] | None = None) -> None:
    init_db()
    with sqlite3.connect(db_path()) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO checks (check_id, status, result, pages) VALUES (?, ?, ?, ?)",
            (
                result["check_id"],
                result["status"],
                json.dumps(result, ensure_ascii=False),
                json.dumps(pages or {}, ensure_ascii=False),
            ),
        )


def load_check(check_id: str) -> dict[str, Any] | None:
    init_db()
    with sqlite3.connect(db_path()) as connection:
        row = connection.execute(
            "SELECT result FROM checks WHERE check_id = ?", (check_id,)
        ).fetchone()
    return json.loads(row[0]) if row else None


def load_pages(check_id: str) -> dict[str, Any]:
    init_db()
    with sqlite3.connect(db_path()) as connection:
        row = connection.execute(
            "SELECT pages FROM checks WHERE check_id = ?", (check_id,)
        ).fetchone()
    return json.loads(row[0]) if row else {}
