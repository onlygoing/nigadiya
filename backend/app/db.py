"""Shared SQLite connection helper.

``sqlite3.connect`` used as a context manager only manages the transaction; it
does not close the connection. Every database call in the project goes through
:func:`open_db`, which commits/rolls back *and* closes the handle.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def open_db(path: Path | str) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    connection = sqlite3.connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()
