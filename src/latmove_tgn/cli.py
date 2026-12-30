"""Command-line entry point."""

import typer

from latmove_tgn import __version__

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Run temporal graph lateral-movement research commands."""


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


if __name__ == "__main__":
    app()
