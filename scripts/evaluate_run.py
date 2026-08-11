"""Validate a saved experiment run."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.evaluation.run_repository import validate_run

app = typer.Typer()


@app.command()
def evaluate(run_dir: Annotated[Path, typer.Option()]) -> None:
    """Fail unless a saved run is complete and internally consistent."""

    report = validate_run(run_dir)
    if not report.passed:
        for error in report.errors:
            typer.echo(f"ERROR: {error}", err=True)
        raise typer.Exit(1)
    typer.echo("run validation passed")


if __name__ == "__main__":
    app()
