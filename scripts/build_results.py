"""Build or validate the paper-ready results directory."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.config import load_config
from latmove_tgn.reporting.aggregate import build_results
from latmove_tgn.reporting.validate import validate_results

app = typer.Typer()


@app.command()
def build(
    run_root: Annotated[Path, typer.Option()] = Path("artifacts/runs"),
    output: Annotated[Path, typer.Option()] = Path("results"),
    config: Annotated[Path, typer.Option()] = Path("configs/dev.yaml"),
    run_set_manifest: Annotated[Path | None, typer.Option()] = None,
    validate_only: Annotated[bool, typer.Option()] = False,
) -> None:
    """Aggregate runs or validate an existing results package."""

    if validate_only:
        report = validate_results(output)
        if not report.passed:
            for error in report.errors:
                typer.echo(f"ERROR: {error}", err=True)
            raise typer.Exit(1)
        typer.echo("results validation passed")
        return
    active_manifest = run_set_manifest or run_root / (
        f"{config.stem}-active-run-set.json"
    )
    manifest = build_results(
        run_root,
        output,
        config=load_config(config),
        config_source=config,
        run_set_manifest=active_manifest,
    )
    source_run_ids = manifest["source_run_ids"]
    if not isinstance(source_run_ids, list):
        raise typer.Exit(1)
    typer.echo(
        f"built {len(source_run_ids)} runs into {output}"
    )


if __name__ == "__main__":
    app()
