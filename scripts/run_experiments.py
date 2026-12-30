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
    run_set_manifest: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Run all models, seeds, budgets, and ablations."""

    active_manifest = run_set_manifest or run_root / (
        f"{config.stem}-active-run-set.json"
    )
    manifests = run_matrix(
        load_config(config),
        run_root,
        progress=typer.echo,
        run_set_manifest=active_manifest,
    )
    for manifest in manifests:
        typer.echo(manifest.run_id)
    typer.echo(f"active run set: {active_manifest}")


if __name__ == "__main__":
    app()
