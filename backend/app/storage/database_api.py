"""Ouverture d'une base combinant les schémas E2 et E4."""
from __future__ import annotations

import sqlite3

from backend.app.security.db import connect, init_security_db
from backend.app.storage.migrations import init_storage_db


def connect_database(db_path: str) -> sqlite3.Connection:
    """Ouvre SQLite avec les mêmes réglages de concurrence que E2."""
    return connect(db_path)


def init_database(conn: sqlite3.Connection) -> sqlite3.Connection:
    """Initialise E2 puis E4 sans remplacer les tables de sécurité."""
    init_security_db(conn)
    init_storage_db(conn)
    return conn


def open_database(db_path: str) -> sqlite3.Connection:
    """Connexion + initialisation idempotente des deux schémas."""
    conn = connect_database(db_path)
    try:
        return init_database(conn)
    except Exception:
        conn.close()
        raise


def table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {row["name"] for row in rows}
