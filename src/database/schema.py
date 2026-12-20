"""Idempotent schema application (safe on an existing database).

`seed_database()` applies schema.sql only when initializing. The Settings
feature adds tables to an already-populated DB, so callers that need them
run this helper first: every statement is CREATE ... IF NOT EXISTS, so it
is a no-op when the schema is already current.
"""
from __future__ import annotations

from pathlib import Path

from src.database.connection import get_connection

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def ensure_schema(db_path: str | None = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(_SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


__all__ = ["ensure_schema"]
