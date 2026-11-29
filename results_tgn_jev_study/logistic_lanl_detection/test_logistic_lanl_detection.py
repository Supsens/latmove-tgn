"""Exercise the evaluation rules and verify saved results against frozen inputs."""

import importlib
import json

import numpy as np
import polars as pl
import pytest


@pytest.fixture
def runner():
    try:
        return importlib.import_module("run_logistic_lanl_detection")
    except ModuleNotFoundError as error:
        if error.name != "run_logistic_lanl_detection":
            raise
        pytest.fail("The logistic evaluation runner is not implemented")


def test_tied_cutoff_never_exceeds_budget(runner):
    assert runner.validation_rule(np.array([0.6, 0.9, 0.6, 0.2]), 500_000) == (0.6, "strict", 1)


def test_unique_cutoff_is_inclusive(runner):
    assert runner.validation_rule(np.array([0.6, 0.9, 0.5, 0.2]), 500_000) == (0.6, "inclusive", 2)


def test_under_one_allowed_validation_alert_disables_alerts(runner):
    assert runner.validation_rule(np.array([1.0, 0.2]), 1_000) == (1.0, "strict", 0)


def test_training_statistics_leave_flow_indicators_and_constant_scale_unchanged(runner):
    matrix = np.array([[1.0, 1.0, 0.0, 2.0], [5.0, 1.0, 1.0, 2.0]])
    columns = ("feature_regular", "feature_flow_source_available", "feature_matched", "feature_constant")
    mean, std = runner.training_statistics(matrix, columns)
    np.testing.assert_array_equal(mean, [3, 0, 0, 2])
    np.testing.assert_array_equal(std, [2, 1, 1, 1])


def test_alignment_rejects_labels_changed_on_same_events(runner):
    left = pl.DataFrame({"event_id": [3, 9], "timestamp": [6, 7], "label": [1, 0]})
    right = left.with_columns(pl.Series("label", [0, 1]))
    with pytest.raises(ValueError, match="alignment"):
        runner.require_alignment(left, right, ("event_id", "timestamp", "label"))


def test_false_alert_rate_uses_negative_labeled_rows(runner):
    metrics = runner.event_metrics(np.array([1, 1, 0, 0, 0]), np.array([0.95, 0.4, 0.8, 0.2, 0.1]), 0.8, "inclusive")
    assert metrics["true_alerts"] == metrics["false_alerts"] == 1
    assert metrics["precision"] == metrics["recall"] == metrics["f1"] == 0.5
    assert metrics["false_alerts_per_million"] == pytest.approx(1_000_000 / 3)


def test_pinned_artifacts_reproduce_report(runner):
    summary = json.loads((runner.HERE / "summary.json").read_text(encoding="utf-8"))
    validation = pl.read_parquet(runner.HERE / "validation_predictions.parquet")
    test = pl.read_parquet(runner.HERE / "test_predictions.parquet")
    assert (validation.height, validation["label"].sum()) == (100_052, 52)
    assert (test.height, test["label"].sum()) == (250_050, 50)
    row = summary["row"]
    threshold, semantics, count = runner.validation_rule(validation["anomaly_score"].to_numpy(), 1_000)
    assert (threshold, semantics, count) == (row["threshold"], row["threshold_semantics"], 100)
    for key, value in runner.event_metrics(test["label"].to_numpy(), test["anomaly_score"].to_numpy(), threshold, semantics).items():
        assert row[key] == value
    np.testing.assert_array_equal(test["is_alert"].to_numpy(), runner.apply_rule(test["anomaly_score"].to_numpy(), threshold, semantics))
    for line in (runner.HERE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, filename = line.split("  ", maxsplit=1)
        assert runner.sha_file(runner.HERE / filename) == digest
