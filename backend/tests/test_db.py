"""Regression tests for the shared SQLite connection helper."""

from __future__ import annotations

import sqlite3

import pytest

from app.db import open_db


def test_open_db_closes_connection_after_success(tmp_path) -> None:
    path = tmp_path / "checks.sqlite3"
    with open_db(path) as connection:
        connection.execute("CREATE TABLE items (name TEXT)")
        connection.execute("INSERT INTO items VALUES ('fact')")

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT name FROM items")

    with open_db(path) as reader:
        assert reader.execute("SELECT name FROM items").fetchone() == ("fact",)


def test_open_db_rolls_back_on_error(tmp_path) -> None:
    path = tmp_path / "checks.sqlite3"
    with open_db(path) as connection:
        connection.execute("CREATE TABLE items (name TEXT)")

    with pytest.raises(RuntimeError, match="stop"):
        with open_db(path) as connection:
            connection.execute("INSERT INTO items VALUES ('ghost')")
            raise RuntimeError("stop")

    with open_db(path) as reader:
        assert reader.execute("SELECT COUNT(*) FROM items").fetchone() == (0,)
