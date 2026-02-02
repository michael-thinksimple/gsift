"""LLM-based summarization via LiteLLM.

IMPORTANT: Per user requirement, extraction stores FULL content (no truncation).
Summarization passes the FULL extracted content to the LLM. The LLM provider
handles its own context limits - we do NOT truncate at the application level.

For very large documents that exceed LLM context limits, the LLM will either:
1. Process what fits in context (most providers handle this gracefully)
2. Return an error which we capture in SummaryResult.error

This respects the user's "Extract full content (no truncation)" requirement
while acknowledging that LLM context windows are a provider constraint, not
an application design choice.
"""

import litellm
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from gsift.extraction.base import SummaryResult
from gsift.core.config import LLMConfig

# Retry on rate limits and transient errors
RETRYABLE_ERRORS = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.APIConnectionError,
)

SUMMARY_PROMPT = """Summarize this document for search indexing. Include:
1. A concise summary (2-4 sentences) describing the main content
2. Key topics and themes
3. 3-5 relevant keywords as tags

Format:
SUMMARY: [your summary]
KEYWORDS: [comma-separated keywords]

Document content:
{content}"""


class Summarizer:
    """Generate summaries from extracted content using LLM.

    Content handling:
    - Full extracted content is passed to the LLM (no application truncation)
    - The LLM provider handles its own context limits
    - If content exceeds LLM context, the provider returns an error which
      we capture in SummaryResult.error

    This design honors the user requirement "Extract full content (no truncation)"
    while working within LLM provider constraints.
    """

    def __init__(self, config: LLMConfig) -> None:
        """Initialize summarizer with LLM configuration.

        Args:
            config: LLM configuration with model and token limits
        """
        self._config = config

    def summarize(self, file_id: str, content: str) -> SummaryResult:
        """Generate a summary for extracted content.

        Args:
            file_id: File identifier
            content: Full extracted text content (not truncated)

        Returns:
            SummaryResult with summary text or error
        """
        if not content or not content.strip():
            return SummaryResult(
                file_id=file_id,
                summary="",
                success=False,
                error="Empty content",
            )

        try:
            # Scale max_tokens based on content length
            max_tokens = self._get_max_tokens(len(content))

            # Pass full content to LLM - no application-level truncation
            # LLM provider handles its own context limits
            response = self._call_llm(content, max_tokens)

            return SummaryResult(
                file_id=file_id,
                summary=response,
                success=True,
                tokens_used=self._estimate_tokens(response),
            )
        except Exception as e:
            # Capture LLM errors (including context length errors)
            return SummaryResult(
                file_id=file_id,
                summary="",
                success=False,
                error=str(e),
            )

    def _get_max_tokens(self, content_length: int) -> int:
        """Get max tokens based on content length.

        Args:
            content_length: Number of characters in content.

        Returns:
            Max tokens for the response.
        """
        if content_length < 1000:
            return self._config.max_tokens_short
        elif content_length < 10000:
            return self._config.max_tokens_medium
        else:
            return self._config.max_tokens_long

    @retry(
        retry=retry_if_exception_type(RETRYABLE_ERRORS),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=60),
    )
    def _call_llm(self, content: str, max_tokens: int) -> str:
        """Call LLM via LiteLLM with retry logic.

        Passes full content - the LLM provider handles context limits.

        Args:
            content: Full document content.
            max_tokens: Maximum tokens for response.

        Returns:
            Generated summary text.
        """
        response = litellm.completion(
            model=self._config.model,
            messages=[
                {"role": "user", "content": SUMMARY_PROMPT.format(content=content)}
            ],
            max_tokens=max_tokens,
            temperature=self._config.temperature,
        )
        return response.choices[0].message.content

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate (4 chars per token).

        Args:
            text: Text to estimate tokens for.

        Returns:
            Estimated token count.
        """
        return len(text) // 4
