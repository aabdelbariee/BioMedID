"""Compatibilité E4 : API de base combinant sécurité E2 et stockage métier."""

from backend.app.storage.database_api import (
    connect_database,
    init_database,
    open_database,
    table_names,
)

__all__ = ["connect_database", "init_database", "open_database", "table_names"]
