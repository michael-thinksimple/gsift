"""gsift storage module.

This module provides storage abstractions for gsift:
- MetadataStore: Protocol for storing file metadata (SQLite implementation)
- VectorStore: Protocol for storing embeddings (ChromaDB implementation)
"""

from gsift.storage.interfaces import MetadataStore, VectorStore
from gsift.storage.metadata import SQLiteMetadataStore
from gsift.storage.models import Base, CrawlCheckpoint, File, Permission, ProcessingStatus
from gsift.storage.vectors import ChromaVectorStore

__all__ = [
    "MetadataStore",
    "VectorStore",
    "SQLiteMetadataStore",
    "ChromaVectorStore",
    "Base",
    "CrawlCheckpoint",
    "File",
    "Permission",
    "ProcessingStatus",
]
