"""Abstract base class for all source connectors."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


class BaseConnector(ABC):
    """All connectors must implement sync() and validate_config()."""

    # Identifier used in source_configs.source_type
    SOURCE_TYPE: str = ""

    def __init__(self, credentials: dict[str, Any], settings: dict[str, Any]):
        self.credentials = credentials
        self.settings = settings

    @abstractmethod
    def validate_config(self) -> None:
        """Raise ValueError with a human-readable message if credentials/settings are invalid."""

    @abstractmethod
    def sync(self, project_id: int, chroma: ChromaStore, sqlite: SQLiteStore) -> dict[str, Any]:
        """
        Ingest data into chroma/sqlite for the given project.
        Returns a summary dict, e.g. {"synced": 42, "skipped": 5}.
        """
