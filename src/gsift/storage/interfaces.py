"""Storage interface protocols for gsift.

This module defines the abstract protocols that storage implementations must follow.
Using Protocol (structural typing) rather than ABC for more Pythonic interface contracts.
"""

from typing import List, Optional, Protocol


class MetadataStore(Protocol):
    """Protocol for metadata storage operations.

    Implementations store file metadata (names, paths, permissions, etc.) in a
    queryable format. The default implementation uses SQLite via SQLAlchemy.
    """

    def initialize(self) -> None:
        """Create tables/schema if not exists.

        This method should be idempotent - safe to call multiple times.
        """
        ...

    def get_file(self, file_id: str) -> Optional[dict]:
        """Retrieve file metadata by Google Drive file ID.

        Args:
            file_id: The Google Drive file ID (44-character string).

        Returns:
            Dictionary containing file metadata if found, None otherwise.
            Expected keys: file_id, name, mime_type, path, parent_id, etc.
        """
        ...

    def upsert_file(self, file_id: str, metadata: dict) -> None:
        """Insert or update file metadata.

        If the file exists, update its metadata. Otherwise, insert a new record.

        Args:
            file_id: The Google Drive file ID.
            metadata: Dictionary of file metadata fields to store.
        """
        ...

    def list_pending(self, limit: int = 100) -> List[dict]:
        """Get files pending processing (embedding generation).

        Args:
            limit: Maximum number of files to return.

        Returns:
            List of file metadata dictionaries for files that need processing.
        """
        ...

    def delete_file(self, file_id: str) -> None:
        """Remove file metadata by ID.

        Args:
            file_id: The Google Drive file ID to delete.
        """
        ...

    def close(self) -> None:
        """Clean up resources (close connections, etc.).

        Should be called when the store is no longer needed.
        """
        ...


class VectorStore(Protocol):
    """Protocol for vector storage operations.

    Implementations store document embeddings for semantic similarity search.
    The default implementation uses ChromaDB.
    """

    def initialize(self) -> None:
        """Initialize collection/index.

        This method should be idempotent - safe to call multiple times.
        Creates the vector collection if it doesn't exist.
        """
        ...

    def add(self, file_id: str, embedding: List[float], metadata: dict) -> None:
        """Add embedding with metadata for a file.

        If an embedding for the file_id already exists, it should be updated.

        Args:
            file_id: The Google Drive file ID (used as document ID).
            embedding: The embedding vector (list of floats).
            metadata: Additional metadata to store with the embedding.
        """
        ...

    def query(self, embedding: List[float], n_results: int = 10) -> List[dict]:
        """Query similar embeddings.

        Args:
            embedding: The query embedding vector.
            n_results: Maximum number of results to return.

        Returns:
            List of result dictionaries containing:
                - file_id: The matching file's ID
                - metadata: The stored metadata
                - distance: Similarity distance (lower is more similar)
        """
        ...

    def delete(self, file_id: str) -> None:
        """Remove embedding by file ID.

        Args:
            file_id: The Google Drive file ID whose embedding to delete.
        """
        ...

    def close(self) -> None:
        """Clean up resources.

        Should be called when the store is no longer needed.
        """
        ...
