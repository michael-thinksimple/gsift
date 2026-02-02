"""Base types for content extraction."""

from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass
class ExtractionResult:
    """Result of extracting content from a file.

    Attributes:
        file_id: The Google Drive file ID.
        content: Extracted text/markdown content.
        success: Whether extraction succeeded.
        error: Error message if extraction failed.
        mime_type: Original MIME type of the file.
    """

    file_id: str
    content: str
    success: bool
    error: Optional[str] = None
    mime_type: Optional[str] = None


@dataclass
class SummaryResult:
    """Result of LLM summarization.

    Attributes:
        file_id: The Google Drive file ID.
        summary: Generated summary text.
        success: Whether summarization succeeded.
        error: Error message if summarization failed.
        tokens_used: Number of tokens consumed (for cost tracking).
    """

    file_id: str
    summary: str
    success: bool
    error: Optional[str] = None
    tokens_used: Optional[int] = None


class Extractor(Protocol):
    """Protocol for content extractors.

    Implementations should handle specific MIME types and extract
    text content from files for embedding and summarization.
    """

    def can_extract(self, mime_type: str) -> bool:
        """Check if this extractor handles the given MIME type.

        Args:
            mime_type: The MIME type to check.

        Returns:
            True if this extractor can handle the MIME type.
        """
        ...

    def extract(self, file_id: str, mime_type: str) -> ExtractionResult:
        """Extract text content from a file.

        Args:
            file_id: The Google Drive file ID.
            mime_type: The MIME type of the file.

        Returns:
            ExtractionResult with extracted content or error.
        """
        ...
