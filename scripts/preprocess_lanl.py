"""Preprocess official LANL or tracked fixture data."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl

app = typer.Typer()


@app.command()
def preprocess(
    config: Annotated[Path, typer.Option()] = Path("configs/paper.yaml"),
) -> None:
    """Build deterministic chronological Parquet partitions."""

    manifest = preprocess_lanl(load_config(config), progress=typer.echo)
    typer.echo(
        f"processed {manifest.event_count} events to {manifest.output_dir} "
        f"(dataset {manifest.dataset_hash[:12]})"
    )


if __name__ == "__main__":
    app()
