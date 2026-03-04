"""FastAPI application for gsift server.

Security: Binds ONLY to Tailscale interface (100.x.x.x).
Refuses to start if no Tailscale interface is found.
"""

import ipaddress
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import psutil


def get_tailscale_ip() -> Optional[str]:
    """Find the Tailscale interface IP address.

    Returns:
        The Tailscale IP (100.x.x.x) if found, None otherwise.
    """
    for iface_name, addrs in psutil.net_if_addrs().items():
        for addr in addrs:
            if addr.family == socket.AF_INET:
                ip = addr.address
                # Tailscale uses 100.64.0.0/10 (CGNAT range)
                try:
                    ip_obj = ipaddress.ip_address(ip)
                    if ip_obj in ipaddress.ip_network("100.64.0.0/10"):
                        return ip
                except ValueError:
                    continue
    return None


@dataclass
class SearchRequest:
    """Search request parameters."""

    query: str
    limit: int = 25
    offset: int = 0
    folder: Optional[str] = None
    include_summary: bool = False
    type_filter: Optional[str] = None


@dataclass
class SearchResult:
    """Single search result."""

    file_id: str
    name: str
    path: str
    mime_type: str
    web_view_link: Optional[str]
    score: float
    summary: Optional[str] = None
    created_time: Optional[str] = None
    modified_time: Optional[str] = None
    size_bytes: Optional[int] = None


def create_app(
    profile_name: str = "default",
    user_email: Optional[str] = None,
):
    """Create FastAPI application for gsift server.

    Args:
        profile_name: gsift profile to use
        user_email: Email for permission filtering (from server's OAuth)

    Returns:
        FastAPI application instance
    """
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.responses import JSONResponse

    from gsift.core import load_config
    from gsift.core.config import ensure_data_dir
    from gsift.embedding import EmbeddingService
    from gsift.search import Searcher
    from gsift.storage.metadata import SQLiteMetadataStore
    from gsift.storage.vectors import ChromaVectorStore

    app = FastAPI(
        title="gsift",
        description="Semantic search for Google Drive",
        version="1.0.0",
    )

    # Store state
    app.state.profile_name = profile_name
    app.state.user_email = user_email
    app.state.searcher = None

    @app.on_event("startup")
    async def startup():
        """Initialize search services."""
        config = load_config()
        profile_config = config.profiles.get(profile_name)

        if not profile_config:
            raise RuntimeError(f"Profile '{profile_name}' not found")

        data_dir = ensure_data_dir(profile_name)
        db_path = data_dir / "metadata.db"

        if not db_path.exists():
            raise RuntimeError(f"No index found at {db_path}. Run 'gsift index' first.")

        metadata_store = SQLiteMetadataStore(db_path)
        vector_store = ChromaVectorStore(data_dir)
        vector_store.initialize()
        embedding_service = EmbeddingService(profile_config.embedding)

        app.state.searcher = Searcher(
            embedding_service=embedding_service,
            vector_store=vector_store,
            metadata_store=metadata_store,
        )

    @app.get("/health")
    async def health():
        """Health check endpoint."""
        return {"status": "ok", "profile": profile_name}

    @app.get("/search")
    async def search(
        q: str = Query(..., description="Search query"),
        limit: int = Query(25, ge=1, le=100, description="Max results"),
        offset: int = Query(0, ge=0, description="Skip N results"),
        folder: Optional[str] = Query(None, description="Limit to folder path"),
        include_summary: bool = Query(False, description="Include summaries"),
        type: Optional[str] = Query(None, description="Filter by type"),
    ):
        """Search indexed files."""
        if not app.state.searcher:
            raise HTTPException(status_code=503, detail="Server not initialized")

        if not app.state.user_email:
            raise HTTPException(status_code=500, detail="Server user_email not configured")

        filters = {}
        if type:
            filters["type"] = type

        try:
            results = app.state.searcher.search(
                query=q,
                user_email=app.state.user_email,
                limit=limit,
                offset=offset,
                folder=folder,
                include_summary=include_summary,
                filters=filters if filters else None,
            )

            return {
                "query": q,
                "count": len(results),
                "results": [
                    {
                        "file_id": r.file_id,
                        "name": r.name,
                        "path": r.path,
                        "mime_type": r.mime_type,
                        "web_view_link": r.web_view_link,
                        "score": round(r.score, 4),
                        "created_time": r.created_time.isoformat() if r.created_time else None,
                        "modified_time": r.modified_time.isoformat() if r.modified_time else None,
                        "size_bytes": r.size_bytes,
                        **({"summary": r.summary} if r.summary else {}),
                    }
                    for r in results
                ],
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    return app
