"""Query parsing for inline filter extraction."""

import re
from dataclasses import dataclass


@dataclass
class ParsedQuery:
    """Parsed search query with extracted filters.

    Attributes:
        text: Remaining text for semantic search (filters removed)
        filters: Extracted field:value pairs
    """
    text: str
    filters: dict[str, str]


# Pattern: field:value or field:"value with spaces"
_FILTER_PATTERN = re.compile(r'(\w+):(?:"([^"]+)"|(\S+))')


def parse_query(query: str) -> ParsedQuery:
    """Parse query string extracting inline filters.

    Supports filter syntax:
    - type:doc
    - folder:Finance
    - owner:alice@example.com
    - folder:"Q4 Reports" (quoted values with spaces)

    Args:
        query: Raw query string with optional inline filters

    Returns:
        ParsedQuery with text (filters removed) and filters dict

    Examples:
        >>> parse_query("budget report type:doc")
        ParsedQuery(text="budget report", filters={"type": "doc"})

        >>> parse_query('folder:"Q4 Reports" revenue')
        ParsedQuery(text="revenue", filters={"folder": "Q4 Reports"})
    """
    filters: dict[str, str] = {}

    for match in _FILTER_PATTERN.finditer(query):
        field = match.group(1)
        # Group 2 is quoted value, group 3 is unquoted
        value = match.group(2) or match.group(3)
        filters[field] = value

    # Remove filter expressions from query text
    text = _FILTER_PATTERN.sub("", query).strip()
    # Collapse multiple spaces
    text = re.sub(r"\s+", " ", text)

    return ParsedQuery(text=text, filters=filters)
