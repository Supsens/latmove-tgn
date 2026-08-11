"""Execute the configured research experiment matrix."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.config import load_config
from latmove_tgn.evaluation.evaluator import run_matrix

app = typer.Typer()


@app.command()
def run(
    config: Annotated[Path, typer.Option()] = Path("configs/dev.yaml"),
    run_root: Annotated[Path, typer.Option()] = Path("artifacts/runs"),
) -> None:
    """Run all models, seeds, budgets, and ablations."""

    manifests = run_matrix(load_config(config), run_root, progress=typer.echo)
    for manifest in manifests:
        typer.echo(manifest.run_id)


if __name__ == "__main__":
    app()
