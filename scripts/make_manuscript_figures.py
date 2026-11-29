"""Manuscript figures for the AuthChain benchmark and STAR-TGN result.

Reads scenario summary CSVs plus LANL per-seed metrics and writes
PNG+PDF panels into docs/manuscript/figures/:

- F1 recall_by_model: mean unseen-technique recall with bootstrap 95% CI.
- F2 ap_by_model: mean average precision with bootstrap 95% CI.
- F3 ablations: STAR-TGN versus each RPS/RSE/TPA/TIM-off variant.
- F4 risk_trail: past-only taint curves from one STAR-TGN test replay.
- F5 lanl_ap: LANL mean AP with bootstrap 95% CI (STAR included when
  its G4 rows exist in per-seed metrics).
- F6/F7: AuthChain v2 robustness panels (AP and recall) when v2 rows are
  supplied.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Annotated

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import typer

from latmove_tgn.reporting.aggregate import (
    REPORTING_SEED,
    aggregate_values,
    bootstrap_confidence_interval,
)

app = typer.Typer()
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "manuscript" / "figures"

MAIN_MODELS = [
    "tgn_gru_raw_mean",
    "tgn_gru_isotonic_mean",
    "tgn",
    "gru",
    "xgboost_scenario",
    "star_tgn",
    "star_tgn_v2",
    "graphsage",
    "isolation_forest",
    "rarity",
]
ABLATION_MODELS = [
    "star_tgn",
    "star_tgn_no_rps",
    "star_tgn_no_rse",
    "star_tgn_no_tpa",
    "star_tgn_no_tim",
]
V2_MODELS = ["gru", "tgn", "star_tgn", "xgboost_scenario", "rarity"]
ORDER = [
    "tgn_gru_raw_mean",
    "tgn_gru_isotonic_mean",
    "tgn_gru",
    "star_tgn",
    "star_tgn_v2",
    "star_tgn_v2_no_grl",
    "star_tgn_v2_no_hard_negatives",
    "star_tgn_v2_no_risk_gate",
    "tgn",
    "gru",
    "graphsage",
    "isolation_forest",
    "rarity",
    "xgboost_scenario",
    "star_tgn_no_rps",
    "star_tgn_no_rse",
    "star_tgn_no_tpa",
    "star_tgn_no_tim",
]
LABELS = {
    "tgn_gru": "TGN+GRU",
    "tgn_gru_raw_mean": "TGN+GRU raw",
    "tgn_gru_isotonic_mean": "TGN+GRU iso",
    "star_tgn": "STAR-TGN",
    "star_tgn_v2": "STAR-TGN v2",
    "star_tgn_v2_no_grl": "-GRL",
    "star_tgn_v2_no_hard_negatives": "-HN",
    "star_tgn_v2_no_risk_gate": "-Gate",
    "tgn": "TGN",
    "gru": "GRU",
    "graphsage": "GraphSAGE",
    "isolation_forest": "IsolationF",
    "rarity": "Rarity",
    "xgboost_scenario": "XGBoost",
    "star_tgn_no_rps": "-RPS",
    "star_tgn_no_rse": "-RSE",
    "star_tgn_no_tpa": "-TPA",
    "star_tgn_no_tim": "-TIM",
}


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _column(
    rows: list[dict[str, str]], model: str, column: str
) -> tuple[float, ...]:
    values = []
    for row in rows:
        if row.get("model_name") != model:
            continue
        raw = (row.get(column) or "").strip()
        if raw:
            values.append(float(raw))
    return tuple(values)


def _mean_ci(values: tuple[float, ...]) -> tuple[float, float, float]:
    summary = aggregate_values(values)
    low, high = bootstrap_confidence_interval(
        np.asarray(values, dtype=np.float64), REPORTING_SEED
    )
    return summary.mean, low, high


def _panel(
    rows: list[dict[str, str]],
    column: str,
    title: str,
    ylabel: str,
    path: Path,
    models: list[str] | None = None,
) -> dict[str, dict[str, float]]:
    names = [m for m in (models or ORDER) if _column(rows, m, column)]
    means = []
    lows = []
    highs = []
    stats: dict[str, dict[str, float]] = {}
    for name in names:
        mean, low, high = _mean_ci(_column(rows, name, column))
        means.append(mean)
        lows.append(mean - low)
        highs.append(high - mean)
        stats[name] = {"mean": mean, "ci_low": low, "ci_high": high}
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(
        [LABELS[n] for n in names],
        means,
        yerr=[lows, highs],
        capsize=3,
        color="#0e7490",
        ecolor="#1c1917",
    )
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=150)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    return stats


def _risk_trail(path: Path, trail_path: Path) -> None:
    payload = json.loads(trail_path.read_text(encoding="utf-8"))
    events = payload["events"]
    stamps = np.array([e["timestamp"] for e in events], dtype=np.float64)
    src = np.array([e["source_risk"] for e in events], dtype=np.float64)
    dst = np.array([e["destination_risk"] for e in events], dtype=np.float64)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(stamps, src, label="source taint", color="#0e7490", linewidth=1.2)
    ax.plot(stamps, dst, label="destination taint", color="#b91c1c", linewidth=1.6)
    novel = [e for e in events if e["novelty"] >= 1]
    if novel:
        ax.scatter(
            [e["timestamp"] for e in novel],
            [e["destination_risk"] for e in novel],
            facecolors="none",
            edgecolors="#b91c1c",
            label="first contact",
        )
    ax.set_title("Past-only RPS taint during one STAR-TGN test replay")
    ax.set_xlabel("test time (s)")
    ax.set_ylabel("taint")
    ax.set_ylim(-0.05, 1.05)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=150)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)


@app.command()
def make(
    v1: Annotated[Path, typer.Option()] = Path("results/scenario/metrics.csv"),
    v2: Annotated[Path, typer.Option()] = Path("results/scenario/v2_metrics.csv"),
    lanl_per_seed: Annotated[Path, typer.Option()] = Path(
        "results/per_seed/metrics.csv"
    ),
    ensemble: Annotated[Path, typer.Option()] = Path(
        "results/scenario/ensemble_tgn_gru.csv"
    ),
    trail: Annotated[Path, typer.Option()] = Path(
        "artifacts/scenario-runs-v2/"
        "star_tgn-s42-holdWMI-b50000-44936d093d/risk_trail.json"
    ),
    ablations: Annotated[Path | None, typer.Option()] = None,
    lanl_star_ap: Annotated[Path, typer.Option()] = Path(
        "results/scenario/lanl_star_ap.json"
    ),
    out: Annotated[Path, typer.Option()] = DEFAULT_OUT,
) -> None:
    """Render every manuscript panel from current result artifacts."""

    out.mkdir(parents=True, exist_ok=True)
    v1_rows = _read(v1) if v1.is_file() else []
    v2_rows = _read(v2) if v2.is_file() else []
    ensemble_rows = _read(ensemble) if ensemble.is_file() else []
    ablation_rows = (
        _read(ablations) if ablations is not None and ablations.is_file() else []
    )
    rows = v1_rows + ensemble_rows
    if not rows:
        raise typer.BadParameter("no scenario rows found")
    stats = {}
    stats["recall"] = _panel(
        rows,
        "unseen_technique_recall",
        "Unseen-technique recall at 50k alerts/M (AuthChain v1, 5 seeds x 4 held-out)",
        "recall",
        out / "F1_recall_by_model",
        models=MAIN_MODELS,
    )
    stats["ap"] = _panel(
        rows,
        "average_precision",
        "Ranking quality (average precision, AuthChain v1, 5 seeds x 4 held-out)",
        "average precision",
        out / "F2_ap_by_model",
        models=MAIN_MODELS,
    )
    ablation_pool = v1_rows + ablation_rows
    stats["ablation_recall"] = _panel(
        ablation_pool,
        "unseen_technique_recall",
        "RPS/RSE/TPA/TIM ablations: unseen recall (AuthChain v1)",
        "recall",
        out / "F3_ablation_recall",
        models=ABLATION_MODELS,
    )
    if trail.is_file():
        _risk_trail(out / "F4_risk_trail", trail)
    else:
        typer.echo(f"skipping F4 (missing {trail})")
    if lanl_per_seed.is_file():
        lanl = _read(lanl_per_seed)
        if lanl_star_ap.is_file():
            payload = json.loads(lanl_star_ap.read_text(encoding="utf-8"))
            seeds = payload.get("seeds", {})
            assert isinstance(seeds, dict)
            lanl = [
                *lanl,
                *(
                    {"model_name": "star_tgn", "average_precision": str(value)}
                    for value in seeds.values()
                ),
            ]
        present = [m for m in ("gru", "tgn", "star_tgn") if _column(lanl, m, "average_precision")]
        if present:
            stats["lanl_ap"] = _panel(
                lanl,
                "average_precision",
                "LANL mean AP (documented subset, five seeds)",
                "average precision",
                out / "F5_lanl_ap",
                models=present,
            )
    if v2_rows:
        stats["v2_recall"] = _panel(
            v2_rows,
            "unseen_technique_recall",
            "AuthChain v2 robustness: unseen recall",
            "recall",
            out / "F6_v2_recall",
            models=V2_MODELS,
        )
        stats["v2_ap"] = _panel(
            v2_rows,
            "average_precision",
            "AuthChain v2 robustness: average precision",
            "average precision",
            out / "F7_v2_ap",
            models=V2_MODELS,
        )
    (out / "panel_stats.json").write_text(json.dumps(stats, indent=2))
    typer.echo(f"wrote panels + panel_stats.json to {out}")


if __name__ == "__main__":
    app()
