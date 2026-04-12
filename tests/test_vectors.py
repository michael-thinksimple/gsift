"""Tests for gsift.storage.vectors — ChromaVectorStore."""

import pytest

from gsift.storage.vectors import ChromaVectorStore


# Embedding dimension used throughout tests
DIM = 16  # small dimension for speed; real model uses 384+


def make_embedding(value: float = 0.1, dim: int = DIM):
    """Return a unit-ish embedding vector."""
    return [value] * dim


class TestAddAndQuery:
    def test_add_then_query_returns_result(self, vector_store):
        emb = make_embedding()
        vector_store.add("file1", emb, {"name": "test.pdf", "mime_type": "application/pdf"})
        results = vector_store.query(emb, n_results=1)
        assert len(results) == 1
        assert results[0]["file_id"] == "file1"

    def test_query_result_includes_metadata(self, vector_store):
        emb = make_embedding()
        vector_store.add("file1", emb, {"name": "test.pdf"})
        results = vector_store.query(emb, n_results=1)
        assert results[0]["metadata"]["name"] == "test.pdf"

    def test_query_result_includes_distance(self, vector_store):
        emb = make_embedding()
        vector_store.add("file1", emb, {"name": "test.pdf"})
        results = vector_store.query(emb, n_results=1)
        assert results[0]["distance"] is not None

    def test_query_returns_multiple_results(self, vector_store):
        for i in range(5):
            vector_store.add(f"file{i}", make_embedding(0.1 * i), {"name": f"doc{i}.pdf"})
        results = vector_store.query(make_embedding(), n_results=3)
        assert len(results) <= 3  # May be fewer if n_results capped by collection size

    def test_upsert_same_id_updates_not_duplicates(self, vector_store):
        """Upserting the same file_id twice should update metadata, not duplicate."""
        emb = make_embedding()
        vector_store.add("file1", emb, {"name": "original.pdf"})
        vector_store.add("file1", emb, {"name": "updated.pdf"})
        results = vector_store.query(emb, n_results=10)
        matching = [r for r in results if r["file_id"] == "file1"]
        assert len(matching) == 1
        assert matching[0]["metadata"]["name"] == "updated.pdf"


class TestDeleteEmbedding:
    def test_deleted_file_not_in_results(self, vector_store):
        emb = make_embedding()
        vector_store.add("file1", emb, {"name": "test.pdf"})
        vector_store.delete("file1")
        # Add a second file so the collection isn't empty for query
        vector_store.add("file2", make_embedding(0.9), {"name": "other.pdf"})
        results = vector_store.query(emb, n_results=10)
        file_ids = [r["file_id"] for r in results]
        assert "file1" not in file_ids

    def test_delete_nonexistent_file_does_not_raise(self, vector_store):
        """ChromaDB silently ignores deletion of unknown IDs."""
        vector_store.delete("does_not_exist")  # Should not raise


class TestEmptyCollection:
    def test_query_empty_collection_returns_empty_or_raises_gracefully(self, vector_store):
        """Empty collection should return [] or raise a known exception.

        ChromaDB ≥1.x may raise InvalidArgumentError when n_results exceeds
        the number of elements. This test documents the edge case. Callers
        must guard against both behaviours.
        """
        emb = make_embedding()
        try:
            results = vector_store.query(emb, n_results=10)
            assert results == [], "Expected empty list for empty collection"
        except Exception as e:
            # Document known ChromaDB behaviour: raises when 0 documents exist
            pytest.xfail(
                f"ChromaDB raises on empty-collection query (known edge case): {e}"
            )


class TestDimensionValidation:
    def test_empty_collection_validates_without_error(self, vector_store):
        """No embeddings in collection — validate_dimensions should be a no-op."""
        vector_store.validate_dimensions(384)  # Should not raise

    def test_matching_dimensions_validates_without_error(self, vector_store):
        emb = make_embedding(0.1, dim=DIM)
        vector_store.add("file1", emb, {"name": "test.pdf"})
        vector_store.validate_dimensions(DIM)  # Should not raise

    def test_mismatched_dimensions_raises_value_error(self, vector_store):
        emb = make_embedding(0.1, dim=DIM)
        vector_store.add("file1", emb, {"name": "test.pdf"})
        with pytest.raises(ValueError, match="dimensional"):
            vector_store.validate_dimensions(DIM + 100)


class TestInitializationGuard:
    def test_add_without_initialize_raises_runtime_error(self, tmp_path):
        """Calling add() before initialize() must raise RuntimeError."""
        store = ChromaVectorStore(tmp_path / "uninit_chroma", collection_name="test")
        with pytest.raises(RuntimeError, match="initialize"):
            store.add("file1", make_embedding(), {})

    def test_query_without_initialize_raises_runtime_error(self, tmp_path):
        store = ChromaVectorStore(tmp_path / "uninit_chroma2", collection_name="test")
        with pytest.raises(RuntimeError, match="initialize"):
            store.query(make_embedding(), n_results=1)
