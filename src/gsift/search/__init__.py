"""Search module for semantic search with permission filtering."""

from gsift.search.query_parser import ParsedQuery, parse_query
from gsift.search.permission_filter import can_access_file, extract_user_domain
from gsift.search.searcher import SearchResult, Searcher, distance_to_score

__all__ = [
    "ParsedQuery",
    "parse_query",
    "can_access_file",
    "extract_user_domain",
    "SearchResult",
    "Searcher",
    "distance_to_score",
]
