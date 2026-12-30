import json

import numpy as np
import polars as pl
import pytest

from cloud.phase2.regenerate_canonical import check_alignment, verify_saved_metrics
from cloud.phase2.uncertainty import paired_ap_intervals
from latmove_tgn.evaluation.paired_v3 import paired_ap_difference


def test_efficient_paired_bootstrap_matches_weighted_ap_with_ties_and_empty_blocks():
    labels = np.array([1, 0, 1, 0, 0, 0, 0, 0])
    times = np.array([0, 1, 2, 3, 10, 11, 20, 21])
    a = np.array([[.5, .5, .3, .2, .9, .4, .1, .1],
                  [.1, .1, .9, .9, .2, .3, .4, .4]])
    b = np.array([[.2, .2, .3, .5, .5, .1, .1, .1],
                  [.8, .1, .8, .8, .5, .4, .3, .2]])
    expected = paired_ap_difference(labels, a, b, times, block_seconds=10,
                                    repetitions=500, seed=42)
    actual = paired_ap_intervals(labels, a, b, times, block_seconds=10,
                                 repetitions=500, seed=42)
    assert actual["mean_ap_difference"] == expected["mean_ap_difference"]
    np.testing.assert_allclose(actual["ci95"], expected["ci95"], atol=1e-14)
    assert actual["no_positive_replicates"] == expected["no_positive_replicates"] > 0
    assert actual["familywise_ci95"][0] <= actual["ci95"][0]
    assert actual["familywise_ci95"][1] >= actual["ci95"][1]


def test_all_tied_scores_have_zero_paired_difference():
    result = paired_ap_intervals([1, 0, 0, 1], [.5] * 4, [.5] * 4,
                                 [0, 10, 20, 30], block_seconds=10)
    assert result["ci95"] == [0., 0.]
    assert result["familywise_ci95"] == [0., 0.]


@pytest.mark.parametrize("labels,times", [([1, 2], [0, 10]), ([0, 0], [0, 10]),
                                        ([1, 0], [0, float("nan")])])
def test_invalid_bootstrap_inputs_fail_explicitly(labels, times):
    with pytest.raises(ValueError):
        paired_ap_intervals(labels, [.1, .2], [.3, .4], times, block_seconds=10)


def test_alignment_rejects_permuted_and_duplicated_events():
    reference = pl.DataFrame({"event_id": ["a", "b"], "timestamp": [1, 2], "label": [0, 1]})
    check_alignment(None, reference, reference.columns)
    with pytest.raises(ValueError, match="identical unique chronological"):
        check_alignment(reference, reference.reverse(), reference.columns)
    with pytest.raises(ValueError, match="identical unique chronological"):
        check_alignment(None, pl.concat([reference, reference]), reference.columns)


def test_metric_audit_checks_scalar_summaries_and_serialized_pr_curves():
    full = {"tp": 1, "average_precision": .5, "pr_precision": (.5, 1.),
            "pr_recall": (1., 0.), "pr_thresholds": (.2,)}
    scalar = {"tp": 1, "average_precision": .5}
    serialized = json.loads(json.dumps(full))
    assert verify_saved_metrics(full, scalar, scalar, serialized) == scalar
    with pytest.raises(ValueError, match="scalar metrics"):
        verify_saved_metrics(full, {**scalar, "tp": 2}, scalar, serialized)
    with pytest.raises(ValueError, match="PR curves"):
        verify_saved_metrics(full, scalar, scalar, {**serialized, "pr_precision": [.4, 1.]})
