"""Generate or verify the deterministic AuthChain scenario benchmark."""

from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.datasets.authchain import (
    AuthChainSpec,
    verify_authchain,
    write_authchain_bundle,
)

app = typer.Typer()


@app.command()
def generate(
    output_dir: Annotated[Path, typer.Option()] = Path("data/scenarios/authchain"),
    seed: Annotated[int, typer.Option()] = 2026,
    benign_events: Annotated[int, typer.Option()] = 4_000,
    benign_chain_fraction: Annotated[float, typer.Option()] = 0.25,
    scenarios_per_technique: Annotated[int, typer.Option()] = 30,
    verify: Annotated[bool, typer.Option()] = False,
) -> None:
    """Write AuthChain, or confirm the existing CSV matches the spec."""

    spec = AuthChainSpec(
        seed=seed,
        benign_events=benign_events,
        benign_chain_fraction=benign_chain_fraction,
        scenarios_per_technique=scenarios_per_technique,
    )
    if verify:
        if not verify_authchain(output_dir / "authchain.csv", spec):
            typer.echo("AuthChain verification MISMATCH", err=True)
            raise typer.Exit(1)
        typer.echo("AuthChain verified against spec")
        return
    manifest = write_authchain_bundle(output_dir, spec)
    typer.echo(
        f"AuthChain: {manifest['event_count']} events, "
        f"{manifest['path_count']} paths, "
        f"{manifest['benign_event_count']} benign events "
        f"(sha256={str(manifest['sha256'])[:12]})"
    )


if __name__ == "__main__":
    app()
