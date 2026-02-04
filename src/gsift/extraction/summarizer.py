"""LLM-based summarization via LiteLLM or Claude CLI.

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

import subprocess
import tempfile
from pathlib import Path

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

SUMMARY_PROMPT = """Summarize the document below in 2-4 sentences. Include key topics, entities, dates, and details. Output ONLY the summary text with no preamble.

<document>
{content}
</document>"""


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
        return self._clean_response(response.choices[0].message.content)

    def _clean_response(self, text: str) -> str:
        """Clean LLM response of common preamble patterns.

        Args:
            text: Raw LLM response.

        Returns:
            Cleaned summary text.
        """
        if not text:
            return text

        # Remove common label prefixes
        for prefix in ["SUMMARY:", "Summary:", "KEYWORDS:", "Keywords:"]:
            if text.startswith(prefix):
                text = text[len(prefix):].strip()

        # Remove preamble patterns (model explaining what it will do)
        preamble_patterns = [
            "I'll summarize",
            "I will summarize",
            "Here is a summary",
            "Here's a summary",
        ]
        for pattern in preamble_patterns:
            if text.lower().startswith(pattern.lower()):
                # Find the end of the sentence and skip it
                for sep in ["\n\n", "\n", ". "]:
                    idx = text.find(sep)
                    if idx != -1:
                        text = text[idx:].strip(". \n")
                        break

        return text.strip()

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate (4 chars per token).

        Args:
            text: Text to estimate tokens for.

        Returns:
            Estimated token count.
        """
        return len(text) // 4


class ClaudeCLISummarizer:
    """Generate summaries using Claude Code CLI.

    Shells out to the `claude` command for each file, reusing
    the user's existing Claude Code authentication.

    Session Management:
    - Creates a single session for the entire batch using a known UUID
    - Subsequent documents resume the session and use /clear to reset context
    - This avoids creating many individual sessions in the conversation history
    """

    def __init__(self, config: LLMConfig) -> None:
        """Initialize summarizer.

        Args:
            config: LLM configuration (max_tokens settings used for prompt)
        """
        import uuid
        self._config = config
        self._session_id = str(uuid.uuid4())
        self._session_started = False

    @property
    def session_id(self) -> str:
        """Get the session ID used for this summarizer batch."""
        return self._session_id

    def summarize(self, file_id: str, content: str) -> SummaryResult:
        """Generate a summary using Claude CLI.

        Args:
            file_id: File identifier
            content: Full extracted text content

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
            response = self._call_claude_cli(content)

            return SummaryResult(
                file_id=file_id,
                summary=response,
                success=True,
                tokens_used=self._estimate_tokens(response),
            )
        except Exception as e:
            return SummaryResult(
                file_id=file_id,
                summary="",
                success=False,
                error=str(e),
            )

    def _call_claude_cli(self, content: str) -> str:
        """Call Claude CLI with content.

        Uses session management to reuse a single session for the entire batch:
        - First call: creates session with known UUID
        - Subsequent calls: resume session with /clear to reset context

        Args:
            content: Document content to summarize.

        Returns:
            Generated summary text.
        """
        prompt = SUMMARY_PROMPT.format(content=content)

        # For subsequent calls, prefix with /clear to reset context
        if self._session_started:
            prompt = "/clear\n\n" + prompt

        # Write prompt to temp file to avoid shell escaping issues
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False
        ) as f:
            f.write(prompt)
            temp_path = f.name

        try:
            # Build command based on session state
            if self._session_started:
                # Resume existing session
                cmd = ["claude", "-r", self._session_id, "-p", f"@{temp_path}"]
            else:
                # Create new session with known ID
                cmd = ["claude", "--session-id", self._session_id, "-p", f"@{temp_path}"]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,  # 2 minute timeout per file
            )

            if result.returncode != 0:
                raise RuntimeError(f"Claude CLI failed: {result.stderr}")

            # Mark session as started after first successful call
            self._session_started = True

            return self._clean_response(result.stdout.strip())
        finally:
            # Clean up temp file
            Path(temp_path).unlink(missing_ok=True)

    def _clean_response(self, text: str) -> str:
        """Clean LLM response of common preamble patterns.

        Args:
            text: Raw LLM response.

        Returns:
            Cleaned summary text.
        """
        if not text:
            return text

        # Remove common label prefixes
        for prefix in ["SUMMARY:", "Summary:", "KEYWORDS:", "Keywords:"]:
            if text.startswith(prefix):
                text = text[len(prefix):].strip()

        # Remove preamble patterns (model explaining what it will do)
        preamble_patterns = [
            "I'll summarize",
            "I will summarize",
            "Here is a summary",
            "Here's a summary",
        ]
        for pattern in preamble_patterns:
            if text.lower().startswith(pattern.lower()):
                # Find the end of the sentence and skip it
                for sep in ["\n\n", "\n", ". "]:
                    idx = text.find(sep)
                    if idx != -1:
                        text = text[idx:].strip(". \n")
                        break

        return text.strip()

    def _estimate_tokens(self, text: str) -> int:
        """Rough token estimate (4 chars per token)."""
        return len(text) // 4


def create_summarizer(config: LLMConfig):
    """Factory function to create the appropriate summarizer.

    Args:
        config: LLM configuration

    Returns:
        Summarizer instance (LiteLLM or Claude CLI based on config)
    """
    if config.provider == "claude-cli":
        return ClaudeCLISummarizer(config)
    return Summarizer(config)
