"""Isotonic calibration and late fusion of saved scenario checkpoints.

For each (seed, held-out technique) cell this loads the already fitted TGN and
GRU checkpoints from the completed scenario matrix, replays the validation and
test partitions, fits an isotonic mapping from validation scores to validation
labels, applies it to the test scores, and fuses the two calibrated
probabilities with ``mean``. Thresholds are re-selected on the fused
validation scores at the configured budget, so no test label is ever used.

This analysis is exploratory: it was pre-registered as exploratory in
``docs/experiment-protocol.md`` and cannot change any gate verdict. No
retraining occurs.
"""

from __future__ import annotations

import csv
import fnmatch
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Annotated

import numpy as np
import typer
from sklearn.isotonic import IsotonicRegression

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
VARIANTS = ("raw_mean", "isotonic_mean")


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


def _labels(batches: tuple[ModelBatch, ...]) -> np.ndarray:
    return np.asarray(
        [event.label for batch in batches for event in batch.events.events],
        dtype=np.int64,
    )


def _reliability(
    scores: np.ndarray,
    labels: np.ndarray,
    bins: int = 10,
) -> list[dict[str, float]]:
    order = np.argsort(scores, kind="stable")
    rows = []
    for index, chunk in enumerate(np.array_split(order, bins)):
        if chunk.size == 0:
            continue
        rows.append(
            {
                "bin": float(index),
                "count": float(chunk.size),
                "mean_score": float(np.mean(scores[chunk])),
                "positive_rate": float(np.mean(labels[chunk])),
            }
        )
    return rows


def _expected_calibration_error(
    reliability: list[dict[str, float]],
    total: int,
) -> float:
    return float(
        sum(
            abs(row["mean_score"] - row["positive_rate"]) * row["count"] / total
            for row in reliability
        )
    )


def _variant_metrics(
    config: AppConfig,
    variant: str,
    seed: int,
    held_out: str,
    validation_scores: np.ndarray,
    test_scores: np.ndarray,
    test_labels: np.ndarray,
    test_timestamps: np.ndarray,
    data,
    event_ids: dict[str, int],
) -> tuple[dict[str, object], list[dict[str, float]]]:
    rule = select_threshold_for_alert_budget(validation_scores, BUDGET)
    event_metrics = compute_event_metrics(
        test_labels, test_scores, rule, test_timestamps
    )
    decisions = apply_alert_threshold(test_scores, rule)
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
            data.test_events, test_scores, decisions, strict=True
        )
        if is_alert
    )
    paths = build_paths(edges, config.path)
    path_metrics = compute_path_metrics(tuple(paths), data.test_truth, held_out)
    reliability = _reliability(test_scores, test_labels)
    row: dict[str, object] = {
        "run_id": f"{ENSEMBLE_NAME}-{variant}-s{seed}-hold{held_out}-b{BUDGET}",
        "model_name": f"{ENSEMBLE_NAME}_{variant}",
        "seed": seed,
        "held_out_technique": held_out,
        "alert_budget_per_million": BUDGET,
        "threshold": rule.threshold,
        "average_precision": event_metrics.average_precision,
        "precision": event_metrics.precision,
        "recall": event_metrics.recall,
        "f1": event_metrics.f1,
        "false_alerts_per_million": event_metrics.false_alerts_per_million,
        "alert_count": len(edges),
        "path_count": len(paths),
        "scenario_detection_rate": path_metrics.scenario_detection_rate,
        "true_edge_coverage": path_metrics.true_edge_coverage,
        "exact_path_recovery": path_metrics.exact_path_recovery,
        "unseen_technique_recall": path_metrics.unseen_technique_recall,
        "first_alert_delay_seconds": path_metrics.first_alert_delay_seconds,
        "expected_calibration_error": _expected_calibration_error(
            reliability, len(test_labels)
        ),
    }
    for bin_row in reliability:
        bin_row.update(
            {
                "seed": float(seed),
                "held_out_technique": held_out,
                "variant": variant,
            }
        )
    return row, reliability


def calibrate_experiment(
    config: AppConfig,
    run_root: Path,
    seed: int,
    held_out: str,
) -> tuple[list[dict[str, object]], list[dict[str, float]]]:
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

    validation_labels = _labels(data.validation)
    test_labels = _labels(data.test)
    test_timestamps = np.asarray(
        [event.timestamp for batch in data.test for event in batch.events.events],
        dtype=np.int64,
    )

    tgn_val, gru_val = _replay_pair(tgn, gru, validation)
    tgn_test, gru_test = _replay_pair(tgn, gru, test)

    tgn_iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    gru_iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    tgn_iso.fit(tgn_val, validation_labels)
    gru_iso.fit(gru_val, validation_labels)

    raw_val = (tgn_val + gru_val) / 2.0
    raw_test = (tgn_test + gru_test) / 2.0
    iso_val = (tgn_iso.predict(tgn_val) + gru_iso.predict(gru_val)) / 2.0
    iso_test = (tgn_iso.predict(tgn_test) + gru_iso.predict(gru_test)) / 2.0

    rows: list[dict[str, object]] = []
    reliability_rows: list[dict[str, float]] = []
    for variant, val_scores, test_scores in (
        ("raw_mean", raw_val, raw_test),
        ("isotonic_mean", iso_val, iso_test),
    ):
        row, reliability = _variant_metrics(
            config,
            variant,
            seed,
            held_out,
            val_scores,
            test_scores,
            test_labels,
            test_timestamps,
            data,
            event_ids,
        )
        rows.append(row)
        reliability_rows.extend(reliability)
    return rows, reliability_rows


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _write_summary(path: Path, rows: list[dict[str, object]]) -> None:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        grouped[str(row["model_name"])].append(float(row["average_precision"]))
    summary = []
    for model_name, values in sorted(grouped.items()):
        array = np.asarray(values, dtype=np.float64)
        summary.append(
            {
                "model_name": model_name,
                "cells": int(array.size),
                "mean_average_precision": float(array.mean()),
                "std_average_precision": float(array.std(ddof=1))
                if array.size > 1
                else 0.0,
                "min_average_precision": float(array.min()),
                "max_average_precision": float(array.max()),
            }
        )
    _write_csv(path, summary)


@app.command()
def run(
    config: Annotated[Path, typer.Option()] = Path("configs/scenario_final.yaml"),
    run_root: Annotated[Path, typer.Option()] = Path(
        "artifacts/scenario-runs-final"
    ),
    output: Annotated[Path, typer.Option()] = Path(
        "results_final_scenario/fusion_isotonic.csv"
    ),
    reliability_output: Annotated[Path, typer.Option()] = Path(
        "results_final_scenario/fusion_reliability.csv"
    ),
    summary_output: Annotated[Path, typer.Option()] = Path(
        "results_final_scenario/fusion_summary.csv"
    ),
    seeds: Annotated[str, typer.Option()] = "42,43,44,45,46",
    techniques: Annotated[str, typer.Option()] = "WMI,DCOM,PassTheHash,SSH",
) -> None:
    """Calibrate and fuse every TGN+GRU cell for the final scenario matrix."""

    resolved = load_config(config)
    rows: list[dict[str, object]] = []
    reliability_rows: list[dict[str, float]] = []
    for held_out in [t.strip() for t in techniques.split(",") if t.strip()]:
        for seed in [int(s) for s in seeds.split(",") if s.strip()]:
            cell_rows, cell_reliability = calibrate_experiment(
                resolved, run_root, seed, held_out
            )
            rows.extend(cell_rows)
            reliability_rows.extend(cell_reliability)
            for row in cell_rows:
                typer.echo(
                    f"{row['run_id']} ap={float(row['average_precision']):.4f} "
                    f"ece={float(row['expected_calibration_error']):.4f}"
                )
    _write_csv(output, rows)
    _write_csv(reliability_output, reliability_rows)
    _write_summary(summary_output, rows)
    typer.echo(f"wrote {len(rows)} fusion rows to {output}")


if __name__ == "__main__":
    app()
