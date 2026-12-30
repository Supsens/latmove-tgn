"""Late-fusion ensemble of saved TGN + GRU scenario checkpoints (exploratory).

For each (dataset, seed, held-out technique) pair this loads the already
fitted TGN and GRU checkpoints from the completed scenario matrix, replays
validation and test with both scorers, and fuses scores with the single
pre-specified rule ``fused = mean(tgn_score, gru_score)``. Thresholds are
selected on fused validation scores at the configured budget, exactly like
the primary protocol, so the comparison is leakage-controlled.

This analysis was NOT pre-registered: it is reported as exploratory and
cannot retroactively change the G1-G4 verdicts. No retraining occurs.
"""

from __future__ import annotations

import csv
import fnmatch
from dataclasses import replace
from pathlib import Path
from typing import Annotated

import numpy as np
import typer

from latmove_tgn.config import AppConfig, load_config
from latmove_tgn.contracts import AlertEdge, EventBatch
from latmove_tgn.datasets.authchain import KNOWN_TECHNIQUES
from latmove_tgn.datasets.scenario_adapter import (
    ScenarioAdapter,
    temporal_leave_one_technique_out,
)
from latmove_tgn.datasets.scenario_pipeline import (
    prepare_scenario_data,
    scenario_event_ids,
)
from latmove_tgn.evaluation.event_metrics import compute_event_metrics
from latmove_tgn.evaluation.path_metrics import compute_path_metrics
from latmove_tgn.evaluation.scenario_benchmark import load_horizons
from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)
from latmove_tgn.models.base import EventScorer, ModelBatch
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.paths.builder import build_paths

app = typer.Typer()
BUDGET = 50000
ENSEMBLE_NAME = "tgn_gru"


def _strip(batches: tuple[ModelBatch, ...]) -> tuple[ModelBatch, ...]:
    clean = []
    for batch in batches:
        events = tuple(replace(event, label=0) for event in batch.events.events)
        clean.append(ModelBatch(EventBatch(events), batch.features.copy()))
    return tuple(clean)


def _replay_pair(
    first: EventScorer, second: EventScorer, batches: tuple[ModelBatch, ...]
) -> tuple[np.ndarray, np.ndarray]:
    first_scores: list[np.ndarray] = []
    second_scores: list[np.ndarray] = []
    for batch in batches:
        first_scores.append(np.asarray(first.score_before_observe(batch)))
        second_scores.append(np.asarray(second.score_before_observe(batch)))
        first.observe(batch)
        second.observe(batch)
    return np.concatenate(first_scores), np.concatenate(second_scores)


def _find_run_dir(run_root: Path, model: str, seed: int, held_out: str) -> Path:
    pattern = f"{model}-s{seed}-hold{held_out}-b{BUDGET}-*"
    matches = sorted(
        p for p in run_root.iterdir() if p.is_dir() and fnmatch.fnmatch(p.name, pattern)
    )
    if len(matches) != 1:
        raise ValueError(f"expected one run for {pattern}, found {len(matches)}")
    return matches[0]


def fuse_experiment(
    config: AppConfig,
    run_root: Path,
    seed: int,
    held_out: str,
) -> dict[str, object]:
    """Fuse one TGN+GRU cell; returns a ScenarioRunResult-shaped row."""

    scenario_path = config.dataset.scenario_path
    tgn_dir = _find_run_dir(run_root, "tgn", seed, held_out)
    gru_dir = _find_run_dir(run_root, "gru", seed, held_out)
    tgn = TGNScorer.load(tgn_dir / "checkpoint" / "tgn.bin")
    gru = GRULinkScorer.load(gru_dir / "checkpoint" / "gru.bin")

    train_end, validation_end = load_horizons(scenario_path)
    known = tuple(item.name for item in KNOWN_TECHNIQUES)
    events = ScenarioAdapter(scenario_path).events()
    split = temporal_leave_one_technique_out(
        events,
        held_out,
        train_end=train_end,
        validation_end=validation_end,
        known_techniques=known,
    )
    event_ids = scenario_event_ids(events)
    data = prepare_scenario_data(split, event_ids, standardize_features=True)

    train = _strip(data.train)
    validation = _strip(data.validation)
    test = _strip(data.test)
    for scorer in (tgn, gru):
        scorer.reset_state()
        for batch in train:
            scorer.observe(batch)
    tgn_val, gru_val = _replay_pair(tgn, gru, validation)
    fused_val = (tgn_val + gru_val) / 2.0
    rule = select_threshold_for_alert_budget(fused_val, BUDGET)
    tgn_test, gru_test = _replay_pair(tgn, gru, test)
    fused_test = (tgn_test + gru_test) / 2.0

    labels = np.asarray(
        [event.label for batch in data.test for event in batch.events.events],
        dtype=np.int64,
    )
    timestamps = np.asarray(
        [event.timestamp for batch in data.test for event in batch.events.events],
        dtype=np.int64,
    )
    event_metrics = compute_event_metrics(labels, fused_test, rule, timestamps)
    decisions = apply_alert_threshold(fused_test, rule)
    edges = tuple(
        AlertEdge(
            event_id=str(event_ids[event.event_id]),
            timestamp=event.timestamp,
            source=event.source_host,
            destination=event.destination_host,
            score=float(score),
            threshold=rule.threshold,
            threshold_semantics=rule.threshold_semantics,
        )
        for event, score, is_alert in zip(
            data.test_events, fused_test, decisions, strict=True
        )
        if is_alert
    )
    paths = build_paths(edges, config.path)
    path_metrics = compute_path_metrics(tuple(paths), data.test_truth, held_out)
    return {
        "run_id": f"{ENSEMBLE_NAME}-s{seed}-hold{held_out}-b{BUDGET}",
        "model_name": ENSEMBLE_NAME,
        "seed": seed,
        "held_out_technique": held_out,
        "alert_budget_per_million": BUDGET,
        "threshold": rule.threshold,
        "test_event_count": len(data.test_events),
        "test_path_count": len(data.test_truth),
        "alert_count": len(edges),
        "path_count": len(paths),
        "average_precision": event_metrics.average_precision,
        "precision": event_metrics.precision,
        "recall": event_metrics.recall,
        "f1": event_metrics.f1,
        "false_alerts_per_million": event_metrics.false_alerts_per_million,
        "scenario_detection_rate": path_metrics.scenario_detection_rate,
        "true_edge_coverage": path_metrics.true_edge_coverage,
        "exact_path_recovery": path_metrics.exact_path_recovery,
        "unseen_technique_recall": path_metrics.unseen_technique_recall,
        "first_alert_delay_seconds": path_metrics.first_alert_delay_seconds,
    }


@app.command()
def run(
    config: Annotated[Path, typer.Option()] = Path("configs/star_tgn.yaml"),
    run_root: Annotated[Path, typer.Option()] = Path("artifacts/scenario-runs-v1"),
    output: Annotated[Path, typer.Option()] = Path(
        "results/scenario/ensemble_tgn_gru.csv"
    ),
    seeds: Annotated[str, typer.Option()] = "42,43,44",
    techniques: Annotated[str, typer.Option()] = "WMI,DCOM,PassTheHash,SSH",
) -> None:
    """Fuse every TGN+GRU cell and write one CSV row per cell."""

    resolved = load_config(config)
    rows = []
    for held_out in [t.strip() for t in techniques.split(",") if t.strip()]:
        for seed in [int(s) for s in seeds.split(",") if s.strip()]:
            row = fuse_experiment(resolved, run_root, seed, held_out)
            rows.append(row)
            typer.echo(f"{row['run_id']} recall={row['unseen_technique_recall']}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    typer.echo(f"wrote {len(rows)} ensemble rows to {output}")


if __name__ == "__main__":
    app()
