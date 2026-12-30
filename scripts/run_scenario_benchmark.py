"""Run or collect the held-out-technique benchmark over AuthChain scenarios."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.config import load_config
from latmove_tgn.datasets.authchain import KNOWN_TECHNIQUES, UNSEEN_TECHNIQUES
from latmove_tgn.evaluation.scenario_benchmark import (
    collect_results,
    run_scenario_matrix,
    write_summary,
)

app = typer.Typer()


def _parse_list(value: str) -> tuple[str, ...]:
    return tuple(item for item in value.split(",") if item.strip())


def _parse_ints(value: str) -> tuple[int, ...]:
    return tuple(int(item) for item in value.split(",") if item.strip())


@app.command()
def run(
    config: Annotated[Path, typer.Option()] = Path("configs/scenario.yaml"),
    run_root: Annotated[Path, typer.Option()] = Path("artifacts/scenario-runs"),
    output: Annotated[Path, typer.Option()] = Path("results/scenario/metrics.csv"),
    budgets: Annotated[str, typer.Option()] = "10000,50000,100000",
    models: Annotated[str, typer.Option()] = "",
    seeds: Annotated[str, typer.Option()] = "",
    techniques: Annotated[str, typer.Option()] = "",
    raw_features: Annotated[bool, typer.Option()] = False,
) -> None:
    """Benchmark every model against every held-out technique."""

    resolved = load_config(config)
    model_names = (
        _parse_list(models)
        if models.strip()
        else resolved.experiment.models + resolved.experiment.ablations
    )
    seed_values = _parse_ints(seeds) if seeds.strip() else resolved.experiment.seeds
    held_out = (
        _parse_list(techniques)
        if techniques.strip()
        else tuple(item.name for item in UNSEEN_TECHNIQUES)
    )
    known = tuple(item.name for item in KNOWN_TECHNIQUES)
    results = run_scenario_matrix(
        resolved,
        model_names,
        seed_values,
        held_out,
        known,
        _parse_ints(budgets),
        run_root,
        progress=typer.echo,
        standardize_features=not raw_features,
    )
    write_summary(results, output)
    typer.echo(f"wrote {len(results)} scenario runs to {output}")


@app.command()
def collect(
    run_root: Annotated[Path, typer.Option()] = Path("artifacts/scenario-runs"),
    output: Annotated[Path, typer.Option()] = Path("results/scenario/metrics.csv"),
    raw_features: Annotated[bool, typer.Option()] = False,
) -> None:
    """Merge every finished run artifact into one summary table."""

    results = collect_results(run_root, standardize_features=not raw_features)
    write_summary(results, output)
    typer.echo(f"collected {len(results)} scenario runs into {output}")


if __name__ == "__main__":
    app()
