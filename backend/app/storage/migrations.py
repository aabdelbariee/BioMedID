"""Migrations idempotentes du schéma métier E4."""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 2
_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def current_storage_version(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT MAX(version) AS version FROM schema_migrations").fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row["version"] or 0)


def init_storage_db(conn: sqlite3.Connection) -> int:
    """Applique le schéma métier et retourne sa version courante."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    current = current_storage_version(conn)
    if current > SCHEMA_VERSION:
        raise RuntimeError("STORAGE_SCHEMA_VERSION_UNSUPPORTED")
    if current < SCHEMA_VERSION:
        schema = _SCHEMA_PATH.read_text(encoding="utf-8")
        with conn:
            conn.executescript(schema)
            conn.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, _timestamp()),
            )
    else:
        conn.commit()
    return SCHEMA_VERSION
