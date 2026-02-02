"""CLI entry point for gsift.

This module provides the main Typer CLI application with:
- Structured error output (JSON or human-readable) - CLI-07
- Proper exit codes (0 for success, 1 for failure) - CLI-06
- Profile support via --profile flag
- Global --json flag for machine-readable output
"""

import json
import sys
from typing import Any, Optional

import typer

from gsift import __version__
from gsift.cli.errors import GsiftError, format_error, handle_exception
from gsift.core import load_config

app = typer.Typer(
    name="gsift",
    help="Semantic search for Google Drive",
    no_args_is_help=True,
    add_completion=True,
    pretty_exceptions_show_locals=False,  # Don't leak sensitive data
)


# Context key for storing CLI state
CTX_KEY = "gsift_ctx"


def get_ctx(ctx: typer.Context) -> dict[str, Any]:
    """Get the gsift CLI context from Typer context.

    Args:
        ctx: The Typer context.

    Returns:
        Dictionary with CLI state (profile, json_output, verbose).
    """
    return ctx.obj or {}


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    profile: Optional[str] = typer.Option(
        None, "--profile", "-p", help="Profile name"
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Output as JSON"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Verbose output"
    ),
    show_version: bool = typer.Option(
        False, "--version", "-V", help="Show version and exit"
    ),
) -> None:
    """gsift: Semantic search for Google Drive."""
    # Handle --version flag
    if show_version:
        if json_output:
            typer.echo(json.dumps({"version": __version__}))
        else:
            typer.echo(f"gsift {__version__}")
        raise typer.Exit(code=0)

    # Load configuration
    config = load_config()

    # Determine effective profile
    effective_profile = profile
    if effective_profile is None:
        effective_profile = config.default_profile

    # Store context for subcommands
    ctx.obj = {
        "profile": effective_profile,
        "json_output": json_output,
        "verbose": verbose,
        "config": config,
    }

    # Show help if no subcommand
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


@app.command()
def version(ctx: typer.Context) -> None:
    """Show version information."""
    cli_ctx = get_ctx(ctx)
    json_output = cli_ctx.get("json_output", False)

    if json_output:
        typer.echo(json.dumps({"version": __version__}))
    else:
        typer.echo(f"gsift {__version__}")
    raise typer.Exit(code=0)


def cli() -> None:
    """Entry point for CLI.

    Wraps the Typer app with global exception handling to ensure
    proper exit codes and error formatting.
    """
    try:
        app()
    except SystemExit:
        # Let normal exits through
        raise
    except Exception as exc:
        # Determine JSON output from sys.argv (since context may not be available)
        json_output = "--json" in sys.argv
        formatted_error, exit_code = handle_exception(exc, json_output)
        typer.echo(formatted_error, err=True)
        raise typer.Exit(code=exit_code)
