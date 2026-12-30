import numpy as np
import polars as pl
import pytest


def analysis():
    from scripts import compare_kev_lanl as study
    return study


def frame():
    return pl.DataFrame({"event_id": [1, 2, 3, 4, 5, 6], "timestamp": [10, 10, 20, 30, 40, 50],
                         "label": [0, 0, 1, 0, 0, 1], "score": [0.6, 0.6, 0.6, 0.9, 0.1, 0.5]})


def test_join_refuses_mislabeled_or_repeated_event_and_preserves_canonical_order():
    m = analysis()
    truth = frame()
    candidates = truth[[5, 0]].select("event_id", "timestamp", "label")
    assert m.add_scores(candidates, truth.reverse(), ["score"])["score"].to_list() == [0.5, 0.6]
    with pytest.raises(ValueError):
        m.add_scores(candidates.with_columns(pl.lit(0).alias("label")), truth, ["score"])
    with pytest.raises(ValueError):
        m.add_scores(candidates, pl.concat([truth, truth.head(1)]), ["score"])
    with pytest.raises(ValueError):
        m.add_scores(candidates, truth.head(4), ["score"])
    with pytest.raises(ValueError):
        m.add_scores(candidates, truth.with_columns(pl.lit(np.nan).alias("score")), ["score"])


def test_panel_selection_includes_all_annotations_and_is_independent_of_scores_or_input_order():
    m = analysis()
    truth = frame()
    selected = m.panel_keys(truth, 2)
    assert selected.height == 4
    assert selected.filter(pl.col("label") == 1)["event_id"].to_list() == [3, 6]
    assert selected.equals(m.panel_keys(truth.reverse().drop("score"), 2))


def test_queue_review_uses_stable_id_tie_break_and_counts_only_reviewed_events():
    m = analysis()
    # Score 0.9 first, then IDs 1, 2, 3 tied at 0.6; label of ID 3 is not in top 3.
    assert m.queue_hits(frame().reverse(), "score", 3) == 0
    assert m.queue_hits(frame().reverse(), "score", 4) == 1
