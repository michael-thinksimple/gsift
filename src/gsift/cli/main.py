"""CLI entry point for gsift."""

import typer

app = typer.Typer(
    name="gsift",
    help="Semantic search for Google Drive",
    no_args_is_help=True,
)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    show_version: bool = typer.Option(False, "--version", "-V", help="Show version and exit"),
) -> None:
    """gsift: Semantic search for Google Drive."""
    if show_version:
        typer.echo("gsift 0.1.0")
        raise typer.Exit(code=0)
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


@app.command()
def version() -> None:
    """Show version information."""
    typer.echo("gsift 0.1.0")


def cli() -> None:
    """Entry point for CLI."""
    app()
