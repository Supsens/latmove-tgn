"""Run one model experiment."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.config import load_config
from latmove_tgn.evaluation.evaluator import run_experiment

app = typer.Typer()


@app.command()
def train(
    model: Annotated[str, typer.Option()],
    config: Annotated[Path, typer.Option()] = Path("configs/dev.yaml"),
    seed: Annotated[int, typer.Option()] = 42,
    alert_budget: Annotated[int, typer.Option()] = 100_000,
) -> None:
    """Train, evaluate, and save one immutable run."""

    manifest = run_experiment(
        load_config(config),
        model,
        seed,
        alert_budget,
    )
    typer.echo(manifest.run_id)


if __name__ == "__main__":
    app()
