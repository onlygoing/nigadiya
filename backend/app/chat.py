"""Local buyer-supplier chat persistence.

Messages and contracts stay on disk in the backend data volume. No credentials
are stored here.
"""

from __future__ import annotations

import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any

THREAD_ID = "demo-thread"
ROLES = ("buyer", "supplier")
KINDS = ("text", "contract")


def db_path() -> Path:
    return Path(os.getenv("PRECHECK_CHAT_DB_PATH", "data/chat.sqlite3"))


def files_dir() -> Path:
    return db_path().parent / "chat" / THREAD_ID


def init_db() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
    files_dir().mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                sender_role TEXT NOT NULL,
                kind TEXT NOT NULL,
                text TEXT NOT NULL DEFAULT '',
                file_name TEXT,
                file_path TEXT,
                size INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_chat_messages_thread "
            "ON chat_messages (thread_id, created_at)"
        )


def _row_to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "id": row[0],
        "thread_id": row[1],
        "sender_role": row[2],
        "kind": row[3],
        "text": row[4],
        "file_name": row[5],
        "file_path": row[6],
        "size": row[7],
        "created_at": row[8],
    }


def add_text(sender_role: str, text: str) -> dict[str, Any]:
    if sender_role not in ROLES:
        raise ValueError(f"Unknown sender role: {sender_role}")
    message_id = str(uuid.uuid4())
    init_db()
    with sqlite3.connect(db_path()) as connection:
        connection.execute(
            "INSERT INTO chat_messages "
            "(id, thread_id, sender_role, kind, text) VALUES (?, ?, ?, 'text', ?)",
            (message_id, THREAD_ID, sender_role, text),
        )
    return get_message(message_id) or {}


def add_contract(
    sender_role: str, text: str, file_name: str, content: bytes
) -> dict[str, Any]:
    if sender_role not in ROLES:
        raise ValueError(f"Unknown sender role: {sender_role}")
    safe_name = Path(file_name).name
    if not safe_name:
        raise ValueError("Empty file name")
    message_id = str(uuid.uuid4())
    init_db()
    path = files_dir() / f"{message_id}-{safe_name}"
    path.write_bytes(content)
    with sqlite3.connect(db_path()) as connection:
        connection.execute(
            "INSERT INTO chat_messages "
            "(id, thread_id, sender_role, kind, text, file_name, file_path, size) "
            "VALUES (?, ?, ?, 'contract', ?, ?, ?, ?)",
            (message_id, THREAD_ID, sender_role, text, safe_name, str(path), len(content)),
        )
    return get_message(message_id) or {}


def list_messages() -> list[dict[str, Any]]:
    init_db()
    with sqlite3.connect(db_path()) as connection:
        rows = connection.execute(
            "SELECT id, thread_id, sender_role, kind, text, file_name, file_path, "
            "size, created_at FROM chat_messages WHERE thread_id = ? "
            "ORDER BY created_at, rowid",
            (THREAD_ID,),
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_message(message_id: str) -> dict[str, Any] | None:
    init_db()
    with sqlite3.connect(db_path()) as connection:
        row = connection.execute(
            "SELECT id, thread_id, sender_role, kind, text, file_name, file_path, "
            "size, created_at FROM chat_messages WHERE id = ? AND thread_id = ?",
            (message_id, THREAD_ID),
        ).fetchone()
    return _row_to_dict(row) if row else None


def contract_path(message_id: str) -> Path | None:
    message = get_message(message_id)
    if not message or message["kind"] != "contract":
        return None
    path = Path(str(message["file_path"]))
    return path if path.is_file() else None
