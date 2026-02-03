"""Search orchestration with semantic matching and permission filtering."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from gsift.embedding import EmbeddingService
from gsift.search.permission_filter import can_access_file, extract_user_domain
from gsift.search.query_parser import parse_query
from gsift.storage.metadata import SQLiteMetadataStore
from gsift.storage.vectors import ChromaVectorStore


@dataclass
class SearchResult:
    """Single search result with metadata and score.

    Attributes:
        file_id: Google Drive file ID
        name: File name
        path: Full folder path
        mime_type: MIME type
        web_view_link: URL to view file in Drive
        summary: LLM-generated summary (if requested)
        score: Relevance score 0.0-1.0 (higher = more relevant)
        created_time: When file was created in Drive (UTC)
        modified_time: When file was last modified (UTC)
        size_bytes: File size in bytes (None for Google Docs types)
    """
    file_id: str
    name: str
    path: str
    mime_type: str
    web_view_link: Optional[str]
    summary: Optional[str]
    score: float
    created_time: Optional[datetime] = None
    modified_time: Optional[datetime] = None
    size_bytes: Optional[int] = None


def distance_to_score(distance: float) -> float:
    """Convert ChromaDB cosine distance to similarity score.

    ChromaDB with cosine space returns distance (0 = identical, 2 = opposite).
    Convert to score (1.0 = most similar, 0.0 = least similar).

    Args:
        distance: ChromaDB distance value

    Returns:
        Score in range 0.0-1.0
    """
    # Clamp to valid range for edge cases
    return max(0.0, min(1.0, 1.0 - distance))


# MIME type shortcuts for filter expansion
_MIME_TYPE_SHORTCUTS = {
    "doc": "application/vnd.google-apps.document",
    "sheet": "application/vnd.google-apps.spreadsheet",
    "slide": "application/vnd.google-apps.presentation",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class Searcher:
    """Semantic search with permission filtering.

    Orchestrates:
    1. Query parsing (extract inline filters)
    2. Query embedding (same model as documents)
    3. Vector similarity search
    4. Permission filtering
    5. Result enrichment from metadata
    """

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: ChromaVectorStore,
        metadata_store: SQLiteMetadataStore,
    ):
        """Initialize searcher.

        Args:
            embedding_service: For embedding query text
            vector_store: ChromaDB for vector search
            metadata_store: SQLite for file metadata and permissions
        """
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.metadata_store = metadata_store

    def search(
        self,
        query: str,
        user_email: str,
        limit: int = 25,
        offset: int = 0,
        folder: Optional[str] = None,
        include_summary: bool = False,
        filters: Optional[dict[str, str]] = None,
    ) -> list[SearchResult]:
        """Execute semantic search with permission filtering.

        Args:
            query: Natural language search query (may include inline filters)
            user_email: Authenticated user's email for permission filtering
            limit: Maximum results to return (default 25)
            offset: Number of results to skip (default 0 for first page)
            folder: Optional folder path prefix for scoped search
            include_summary: Include summary in results
            filters: Additional metadata filters (type, owner, etc.)

        Returns:
            List of SearchResult objects, sorted by relevance (highest first)
        """
        # Parse inline filters from query
        parsed = parse_query(query)

        # Combine CLI filters with inline filters (inline takes precedence)
        combined_filters = {**(filters or {}), **parsed.filters}

        # Add folder filter if specified
        if folder:
            combined_filters["folder"] = folder

        # Handle filter-only search (empty semantic query)
        if not parsed.text.strip():
            return self._filter_only_search(
                user_email, limit, offset, combined_filters, include_summary
            )

        # Generate query embedding
        query_embedding = self.embedding_service.model.encode(
            parsed.text,
            convert_to_numpy=True,
        ).tolist()

        # Build ChromaDB where clause
        where = self._build_where_clause(combined_filters)

        # Query ChromaDB (fetch extra for permission filtering and offset)
        vector_results = self.vector_store.query(
            embedding=query_embedding,
            n_results=(limit + offset) * 3,  # Fetch extra to account for permission filtering and offset
            where=where,
        )

        # Filter by permissions and enrich with metadata
        return self._process_results(
            vector_results, user_email, limit, offset, include_summary
        )

    def _process_results(
        self,
        vector_results: list[dict],
        user_email: str,
        limit: int,
        offset: int,
        include_summary: bool,
    ) -> list[SearchResult]:
        """Process vector results with permission filtering and enrichment."""
        results: list[SearchResult] = []
        user_domain = extract_user_domain(user_email)
        skipped = 0  # Track skipped results for offset

        for vr in vector_results:
            file_id = vr["file_id"]
            distance = vr.get("distance", 0.0)

            # Get file data with permissions (now includes summary field)
            file_data = self.metadata_store.get_file_with_permissions(file_id)
            if not file_data:
                continue

            # Permission check
            permissions = file_data.get("permissions", [])
            if not can_access_file(user_email, user_domain, permissions):
                continue

            # Handle offset - skip first N valid results
            if skipped < offset:
                skipped += 1
                continue

            # Build result
            results.append(SearchResult(
                file_id=file_id,
                name=file_data.get("name", ""),
                path=file_data.get("path", ""),
                mime_type=file_data.get("mime_type", ""),
                web_view_link=file_data.get("web_view_link"),
                summary=file_data.get("summary") if include_summary else None,
                score=distance_to_score(distance),
                created_time=file_data.get("created_time"),
                modified_time=file_data.get("modified_time"),
                size_bytes=file_data.get("size_bytes"),
            ))

            if len(results) >= limit:
                break

        return results

    def _filter_only_search(
        self,
        user_email: str,
        limit: int,
        offset: int,
        filters: dict[str, str],
        include_summary: bool,
    ) -> list[SearchResult]:
        """Handle search with only filters (no semantic query).

        When query text is empty after filter extraction, return all
        results matching filters without semantic ranking.
        """
        # For filter-only, query all vectors (no embedding needed)
        where = self._build_where_clause(filters)

        # Get all matching vectors (use a larger limit since no semantic ranking)
        vector_results = self.vector_store.query(
            embedding=[0.0] * self.embedding_service.dimensions,  # Dummy embedding
            n_results=(limit + offset) * 5,
            where=where,
        )

        # Process with permission filtering
        results = self._process_results(
            vector_results, user_email, limit, offset, include_summary
        )

        # For filter-only, set score to 1.0 (all equally relevant)
        for r in results:
            r.score = 1.0

        return results

    def _build_where_clause(self, filters: dict[str, str]) -> Optional[dict]:
        """Build ChromaDB where clause from filters."""
        if not filters:
            return None

        conditions = []

        for key, value in filters.items():
            if key == "type":
                # Expand type shortcuts
                mime_type = _MIME_TYPE_SHORTCUTS.get(value.lower(), value)
                # Note: ChromaDB metadata uses what we stored during embedding
                # We need to query file metadata separately for this
                # For now, skip type filter in vector query (filter post-retrieval)
                continue

            if key == "folder":
                # Folder filter: match path prefix
                # ChromaDB where supports $contains for substring
                conditions.append({"path": {"$contains": value}})

            # Add more filter mappings as needed

        if not conditions:
            return None

        if len(conditions) == 1:
            return conditions[0]

        return {"$and": conditions}
