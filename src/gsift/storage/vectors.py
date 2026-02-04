"""ChromaDB vector store implementation.

This module provides the ChromaDB implementation of the VectorStore protocol
for storing and querying document embeddings.
"""

from pathlib import Path
from typing import List, Optional

import chromadb


class ChromaVectorStore:
    """ChromaDB implementation of vector storage.

    Uses ChromaDB with persistent local storage for storing document embeddings
    with metadata for semantic similarity search.

    This class implements the VectorStore protocol.
    """

    def __init__(
        self, data_dir: Path, collection_name: str = "gsift_documents"
    ) -> None:
        """Initialize the ChromaDB vector store.

        Args:
            data_dir: Base directory for ChromaDB storage.
            collection_name: Name of the collection (can be customized per profile).
        """
        self.data_dir = data_dir
        self.collection_name = collection_name
        self._client: Optional[chromadb.PersistentClient] = None
        self._collection: Optional[chromadb.Collection] = None

    def initialize(self) -> None:
        """Initialize ChromaDB collection.

        Creates the chroma/ subdirectory and initializes a persistent client.
        This method is idempotent - safe to call multiple times.
        """
        chroma_path = self.data_dir / "chroma"
        chroma_path.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(path=str(chroma_path))
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},  # Cosine similarity
        )

    @property
    def collection(self) -> chromadb.Collection:
        """Get the ChromaDB collection.

        Returns:
            The initialized ChromaDB collection.

        Raises:
            RuntimeError: If initialize() has not been called.
        """
        if self._collection is None:
            raise RuntimeError(
                "VectorStore not initialized. Call initialize() first."
            )
        return self._collection

    def add(self, file_id: str, embedding: List[float], metadata: dict) -> None:
        """Add embedding with metadata for a file.

        Uses upsert to update existing embeddings if they exist.

        Args:
            file_id: The Google Drive file ID (used as document ID).
            embedding: The embedding vector (list of floats).
            metadata: Additional metadata to store with the embedding.
        """
        self.collection.upsert(
            ids=[file_id],
            embeddings=[embedding],
            metadatas=[metadata],
        )

    def query(
        self,
        embedding: List[float],
        n_results: int = 10,
        where: Optional[dict] = None,
    ) -> List[dict]:
        """Query similar embeddings.

        Args:
            embedding: The query embedding vector.
            n_results: Maximum number of results to return.
            where: Optional metadata filter for the query.

        Returns:
            List of result dictionaries containing:
                - file_id: The matching file's ID
                - metadata: The stored metadata
                - distance: Similarity distance (lower is more similar)
        """
        results = self.collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
            where=where,
        )

        # Format results into list of dicts
        formatted = []
        if results["ids"] is not None and len(results["ids"]) > 0:
            for i, file_id in enumerate(results["ids"][0]):
                formatted.append(
                    {
                        "file_id": file_id,
                        "metadata": (
                            results["metadatas"][0][i] if results["metadatas"] else {}
                        ),
                        "distance": (
                            results["distances"][0][i]
                            if results["distances"]
                            else None
                        ),
                    }
                )
        return formatted

    def delete(self, file_id: str) -> None:
        """Remove embedding by file ID.

        Args:
            file_id: The Google Drive file ID whose embedding to delete.
        """
        self.collection.delete(ids=[file_id])

    def validate_dimensions(self, expected_dim: int) -> None:
        """Validate collection dimensions match expected model dimensions.

        ChromaDB locks dimensions on first add. If switching models,
        collection must be recreated.

        Args:
            expected_dim: Expected embedding dimensions (e.g., 384 for MiniLM)

        Raises:
            ValueError: If dimensions mismatch
        """
        count = self.collection.count()
        if count == 0:
            return  # Empty collection, will be set on first add

        # Get sample to check dimensions
        sample = self.collection.peek(limit=1)
        if sample["embeddings"] is not None and len(sample["embeddings"]) > 0:
            actual_dim = len(sample["embeddings"][0])
            if actual_dim != expected_dim:
                raise ValueError(
                    f"Collection has {actual_dim}-dimensional embeddings but model "
                    f"produces {expected_dim}-dimensional embeddings. "
                    f"Delete the collection to switch models: gsift reset --vectors"
                )

    def close(self) -> None:
        """Clean up resources.

        ChromaDB handles cleanup automatically, but we clear references.
        """
        self._client = None
        self._collection = None
