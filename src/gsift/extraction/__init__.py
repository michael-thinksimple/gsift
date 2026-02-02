"""Content extraction module.

This module provides the infrastructure for extracting text content from
Google Drive files and generating LLM summaries.

Classes:
    ExtractionResult: Result of content extraction from a file.
    SummaryResult: Result of LLM summarization.
    Extractor: Protocol for content extractors.
"""

from gsift.extraction.base import ExtractionResult, Extractor, SummaryResult

__all__ = ["ExtractionResult", "SummaryResult", "Extractor"]
