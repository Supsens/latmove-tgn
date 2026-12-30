"""Structural tests only: these tests do not fit any models on the laptop."""

import importlib

import numpy as np
import polars as pl
import pytest


@pytest.fixture
def runner():
    try:
        return importlib.import_module("run_external_arms")
    except ModuleNotFoundError as error:
        if error.name != "run_external_arms":
            raise
        pytest.fail("External arm runner is not implemented")


def test_allowlist_rejects_a_label_masquerading_as_feature(runner):
    with pytest.raises(ValueError, match="authentication feature"):
        runner.require_feature_order((*runner.AUTH_FEATURES[:-1], "feature_label"))


def test_equal_time_events_stay_in_one_chronological_batch(runner):
    frame = pl.DataFrame({
        "event_id": [9, 4, 2], "timestamp": [12, 10, 10], "source_user": ["u"] * 3,
        "source_host": ["a", "b", "c"], "destination_host": ["b", "c", "a"],
        "authentication_type": ["x"] * 3, "logon_type": ["y"] * 3,
        "success": [True] * 3, "label": [1, 1, 0],
        **{column: np.array([9.0, 4.0, 2.0]) for column in runner.AUTH_FEATURES},
    })
    ordered, batches = runner.to_batches(frame, np.zeros(11), np.ones(11))
    assert ordered["event_id"].to_list() == [2, 4, 9]
    assert [batch.events.event_ids for batch in batches] == [(2, 4), (9,)]
    assert batches[0].features[:, 0].tolist() == [2.0, 4.0]


def test_stateful_observation_gets_labels_stripped(runner):
    from latmove_tgn.contracts import AuthEvent, EventBatch
    from latmove_tgn.models.base import ModelBatch

    def build(timestamp, label):
        event = AuthEvent(timestamp, timestamp, "u", "a", "b", "x", "y", True, label)
        return ModelBatch(EventBatch((event,)), np.zeros((1, 11)))

    class LabelSentinel:
        def __init__(self):
            self.seen = []

        def reset_state(self):
            self.seen.clear()

        def score_before_observe(self, batch):
            assert all(event.label == 0 for event in batch.events.events)
            return np.array([len(self.seen) / 4])

        def observe(self, batch):
            self.seen.extend(event.label for event in batch.events.events)

    scorer = LabelSentinel()
    runner.prime(scorer, (build(5, 1),))
    validation = runner.score(scorer, (build(6, 1),))
    test = runner.score(scorer, (build(7, 1),))
    assert validation.tolist() == [0.25]
    assert test.tolist() == [0.5]
    assert scorer.seen == [0, 0, 0]


def test_no_arm_is_scheduled_in_two_stages(runner):
    scheduled = [name for arms in runner.STAGES.values() for name in arms]
    assert len(scheduled) == len(set(scheduled))
    assert {"logistic", "xgboost_supervised", "tgn", "static_graphsage", "gru", "tgn_attn"} <= set(scheduled)
