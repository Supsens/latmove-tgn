import importlib

import numpy as np
import polars as pl
import pytest


def implementation():
    name = "results_tgn_jev_study.xgb_tgn_fixed.run_fixed_fusion"
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name == name:
            pytest.fail("The predeclared fixed-score fusion is not implemented yet")
        raise


def test_validation_ecdf_uses_upper_rank_for_ties_and_no_test_distribution():
    apply = implementation().validation_percentiles
    validation = np.array([0.2, 0.8, 0.2, 0.1])
    values = np.array([0.0, 0.1, 0.2, 0.5, 0.8, 1.0])
    result = apply(validation, values)
    np.testing.assert_array_equal(result, [0.0, 0.25, 0.75, 0.75, 1.0, 1.0])
    assert apply(validation, np.array([0.5]))[0] == result[3]


def test_fixed_mean_uses_equal_weight_after_each_models_own_mapping():
    fuse = implementation().fixed_fusion
    fused = fuse(np.array([.2, .6]), np.array([.5, .8]),
                 np.array([.3, .9]), np.array([.4, .8]))
    np.testing.assert_array_equal(fused, [.25, 1.0])


def test_tied_cutoff_can_reduce_achieved_validation_budget():
    threshold, semantics, count = implementation().choose_threshold(
        np.array([0.9, 0.7, 0.7, 0.2]), target_count=2
    )
    assert (threshold, semantics, count) == (0.7, "strict", 1)


def test_misaligned_ids_or_labels_are_rejected_even_for_equal_length_frames():
    check = implementation().check_alignment
    left = pl.DataFrame({"event_id": [1, 2], "timestamp": [5, 6], "label": [0, 1]})
    check(left, left.clone(), 2)
    with pytest.raises(ValueError, match="align"):
        check(left, left.with_columns(pl.Series("label", [1, 0])), 2)
    with pytest.raises(ValueError, match="align"):
        check(left, left.reverse(), 2)
    duplicates = left.with_columns(pl.Series("event_id", [1, 1]))
    with pytest.raises(ValueError, match="align"):
        check(duplicates, duplicates, 2)


def test_report_distinguishes_ap_from_threshold_operating_metrics():
    metrics = implementation().evaluate(
        np.array([1, 0, 1, 0]), np.array([.9, .8, .4, .2]), .8, "inclusive"
    )
    assert metrics["average_precision"] == pytest.approx(5 / 6)
    assert metrics["precision"] == metrics["recall"] == metrics["f1"] == .5
    assert metrics["true_alerts"] == metrics["false_alerts"] == 1
    assert metrics["false_alerts_per_million"] == 500000.0
