"""Persistance métier E4, distincte du schéma de sécurité E2."""

from backend.app.storage.database_api import open_database
from backend.app.storage.repositories import StorageRepository

__all__ = ["StorageRepository", "open_database"]
