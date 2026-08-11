from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch, replay_batches
from latmove_tgn.models.tgn import TGNScorer
from tests.unit.models.neural_helpers import neural_batches


def fitted_tgn(epochs: int = 10) -> TGNScorer:
    model = TGNScorer(
        seed=42,
        hidden_dim=8,
        epochs=epochs,
        learning_rate=0.03,
        neighbor_limit=4,
    )
    model.fit(neural_batches())
    return model


def test_tgn_scores_before_memory_update() -> None:
    model = fitted_tgn(epochs=3)
    model.reset_state()
    first = neural_batches()[0]
    before = model.memory_snapshot()
    scores = model.score_before_observe(first)
    assert np.isfinite(scores).all()
    assert model.memory_snapshot() == before
    model.observe(first)
    assert model.observed_event_ids == [1]
    assert model.memory_snapshot() != before


def test_equal_timestamp_events_share_pre_timestamp_memory() -> None:
    model = fitted_tgn(epochs=2)
    model.reset_state()
    original = neural_batches()
    events = (original[0].events.events[0], replace(original[1].events.events[0], timestamp=1))
    batch = ModelBatch(
        EventBatch(events),
        np.concatenate([original[0].features, original[1].features]),
    )
    before = model.memory_snapshot()
    model.score_before_observe(batch)
    assert model.memory_snapshot() == before
    model.observe(batch)
    assert model.observed_event_ids == [1, 2]


def test_out_of_order_batch_is_rejected() -> None:
    model = fitted_tgn(epochs=2)
    model.reset_state()
    model.observe(neural_batches()[1])
    with pytest.raises(ValueError, match="out of order"):
        model.score_before_observe(neural_batches()[0])


def test_replay_does_not_change_learned_weights() -> None:
    model = fitted_tgn(epochs=3)
    model.reset_state()
    before = model.parameter_fingerprint()
    replay_batches(model, neural_batches())
    assert model.parameter_fingerprint() == before


def test_future_batches_cannot_change_prefix_scores() -> None:
    model = fitted_tgn(epochs=3)
    checkpoint = Path("artifacts/test-tgn-prefix.pt")
    try:
        model.save(checkpoint)
        prefix_model = TGNScorer.load(checkpoint)
        full_model = TGNScorer.load(checkpoint)
        prefix = replay_batches(prefix_model, neural_batches()[:2])
        full = replay_batches(full_model, neural_batches())
        np.testing.assert_allclose(prefix, full[:2], rtol=1e-6, atol=1e-6)
    finally:
        checkpoint.unlink(missing_ok=True)
