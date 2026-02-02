"""gsift storage module.

This module provides storage abstractions for gsift:
- MetadataStore: Protocol for storing file metadata (SQLite implementation)
- VectorStore: Protocol for storing embeddings (ChromaDB implementation)
"""

from gsift.storage.interfaces import MetadataStore, VectorStore
from gsift.storage.metadata import SQLiteMetadataStore
from gsift.storage.models import Base, File, Permission, ProcessingStatus

__all__ = [
    "MetadataStore",
    "VectorStore",
    "SQLiteMetadataStore",
    "Base",
    "File",
    "Permission",
    "ProcessingStatus",
]
