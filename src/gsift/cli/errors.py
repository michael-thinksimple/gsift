"""Error formatting utilities for gsift CLI.

This module provides structured error output for the CLI, supporting both
human-readable text and JSON output formats (CLI-07 requirement).
"""

import json
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class GsiftError:
    """Structured error representation for CLI output.

    Attributes:
        code: Error code identifier (e.g., "AUTH_FAILED", "CONFIG_ERROR").
        message: Human-readable error message.
        details: Optional dictionary with additional context.
    """

    code: str
    message: str
    details: Optional[dict[str, Any]] = field(default=None)

    def to_dict(self) -> dict[str, Any]:
        """Convert error to dictionary representation.

        Returns:
            Dictionary with error structure.
        """
        error_dict: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
        }
        if self.details is not None:
            error_dict["details"] = self.details
        return {"error": error_dict}


def format_error(error: GsiftError, json_output: bool) -> str:
    """Format an error for CLI output.

    Args:
        error: The GsiftError to format.
        json_output: If True, return JSON; otherwise return human-readable text.

    Returns:
        Formatted error string.
    """
    if json_output:
        return json.dumps(error.to_dict())
    else:
        return f"Error: {error.message}"


def exception_to_error(exc: Exception) -> GsiftError:
    """Convert an exception to a GsiftError.

    Args:
        exc: The exception to convert.

    Returns:
        A GsiftError with appropriate code and message.
    """
    # Map common exception types to error codes
    exc_type = type(exc).__name__

    error_codes = {
        "FileNotFoundError": "FILE_NOT_FOUND",
        "PermissionError": "PERMISSION_DENIED",
        "ConnectionError": "CONNECTION_ERROR",
        "TimeoutError": "TIMEOUT",
        "ValueError": "INVALID_VALUE",
        "KeyError": "KEY_NOT_FOUND",
        "TypeError": "TYPE_ERROR",
    }

    code = error_codes.get(exc_type, "UNKNOWN_ERROR")
    message = str(exc) if str(exc) else exc_type

    return GsiftError(
        code=code,
        message=message,
        details={"exception_type": exc_type},
    )


def handle_exception(exc: Exception, json_output: bool) -> tuple[str, int]:
    """Handle an exception and return formatted error with exit code.

    Args:
        exc: The exception that occurred.
        json_output: If True, format as JSON; otherwise human-readable.

    Returns:
        Tuple of (formatted_error_string, exit_code).
        Exit code is always 1 for errors.
    """
    error = exception_to_error(exc)
    formatted = format_error(error, json_output)
    return formatted, 1
