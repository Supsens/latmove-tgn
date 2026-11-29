import numpy as np
import polars as pl
import pytest


def test_reorders_only_valid_one_to_one_predictions():
    from scripts.external_auth_scorecard import aligned
    a = pl.DataFrame({"event_id":[21,22], "timestamp":[2,3], "label":[1,0]})
    raw = a.with_columns(pl.Series("anomaly_score", [.9,.1])).reverse()
    assert list(aligned(a, raw)) == [.9,.1]
    with pytest.raises(ValueError):
        aligned(a, raw.with_columns((1-pl.col("label")).alias("label")))
    with pytest.raises(ValueError):
        aligned(a, pl.concat([raw, raw.tail(1)]))


def test_validation_ties_never_force_test_to_emit_k_alerts():
    from scripts.external_auth_scorecard import evaluate_scores
    row = evaluate_scores("a", np.array([.8,.8,.1,.1]), np.array([1,0,1,0]),
                          np.array([.9,.81,.3,.2]), 1)
    assert row["validation_alerts"] == 0
    assert (row["tp"], row["fp"], row["fn"]) == (1,1,1)
    assert row["test_AP"] == pytest.approx((1 + 2/3)/2)


def test_constant_rank_reports_prevalence():
    from scripts.external_auth_scorecard import evaluate_scores
    row = evaluate_scores("a",np.array([1.,1.,1.,1.]),np.array([0,0,0,1]),np.ones(4),1)
    assert row["test_AP"] == .25 and row["tp"] == row["fp"] == 0
