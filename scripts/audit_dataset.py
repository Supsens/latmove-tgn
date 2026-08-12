"""Audit a processed dataset and fail on research-integrity violations."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.config import load_config
from latmove_tgn.data.audit import audit_dataset

app = typer.Typer()


@app.command()
def audit(
    config: Annotated[Path, typer.Option()] = Path("configs/paper.yaml"),
) -> None:
    """Validate processed partitions and their manifest."""

    report = audit_dataset(load_config(config).dataset.processed_dir)
    if not report.passed:
        for error in report.errors:
            typer.echo(f"ERROR: {error}", err=True)
        raise typer.Exit(code=1)
    typer.echo(
        f"audit passed: splits={report.split_counts}; "
        f"redteam_label_rows={report.redteam_label_rows}; "
        f"redteam_join={report.redteam_join}"
    )


if __name__ == "__main__":
    app()
