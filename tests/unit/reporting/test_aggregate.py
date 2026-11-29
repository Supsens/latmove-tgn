from pathlib import Path

import numpy as np
import pytest

from latmove_tgn.reporting.aggregate import (
    RunRecord,
    _aggregate_records,
    _per_seed_rows,
    aggregate_values,
    bootstrap_confidence_interval,
)


def test_aggregate_uses_sample_standard_deviation() -> None:
    summary = aggregate_values((0.7, 0.8, 0.9))
    assert summary.count == 3
    assert summary.mean == pytest.approx(0.8)
    assert summary.standard_deviation == pytest.approx(0.1)
    assert summary.minimum == pytest.approx(0.7)
    assert summary.maximum == pytest.approx(0.9)


def test_bootstrap_interval_is_reproducible_and_ordered() -> None:
    first = bootstrap_confidence_interval(np.array([0.7, 0.8, 0.9]), seed=2026)
    second = bootstrap_confidence_interval(np.array([0.7, 0.8, 0.9]), seed=2026)
    assert first == second
    assert first[0] <= 0.8 <= first[1]


def run_record(run_id: str, seed: int, delay: float | None) -> RunRecord:
    return RunRecord(
        run_dir=Path(run_id),
        run_id=run_id,
        dataset_name="fixture",
        dataset_hash="hash",
        model_name="rarity",
        seed=seed,
        alert_budget_per_million=100,
        validation_event_count=100_000,
        target_validation_alert_count=10,
        achieved_validation_alert_count=9,
        achieved_validation_alerts_per_million=90.0,
        threshold=0.8,
        threshold_semantics="strict",
        event_metrics={
            "precision": 0.5,
            "recall": 0.5,
            "f1": 0.5,
            "average_precision": 0.6,
            "false_alerts_per_million": 20.0,
            "detection_delay_seconds": delay,
        },
        path_metrics={},
        runtime_seconds=1.0,
        memory_delta_mb=2.0,
        test_event_count=3,
        alert_count=1,
        split_event_counts={"train": 1, "validation": 1, "test": 3},
        labelled_event_count=1,
        source_hashes={"auth": "a", "redteam": "b"},
    )


def test_missing_detection_delays_remain_unavailable_in_seed_and_summary_rows() -> None:
    records = [run_record("run-1", 42, None), run_record("run-2", 43, None)]

    seed_rows = _per_seed_rows(records)
    aggregate_row = _aggregate_records(records, bootstrap_samples=25)[0]

    assert [row["detection_delay_seconds"] for row in seed_rows] == [None, None]
    assert aggregate_row["detection_delay_observed_count"] == 0
    assert aggregate_row["detection_delay_mean"] is None
    assert aggregate_row["detection_delay_std"] is None
    assert aggregate_row["detection_delay_ci_low"] is None
    assert aggregate_row["detection_delay_ci_high"] is None


def test_detection_delay_summary_aggregates_only_observed_values() -> None:
    records = [run_record("run-1", 42, None), run_record("run-2", 43, 12.0)]

    aggregate_row = _aggregate_records(records, bootstrap_samples=25)[0]

    assert aggregate_row["detection_delay_observed_count"] == 1
    assert aggregate_row["detection_delay_mean"] == 12.0
    assert aggregate_row["detection_delay_std"] == 0.0
