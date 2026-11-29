from pathlib import Path

import numpy as np
import pytest

from latmove_tgn.contracts import EventBatch
from latmove_tgn.data.lanl_parser import iter_auth_events
from latmove_tgn.data.splits import group_atomic_batches
from latmove_tgn.models.base import ModelBatch, replay_batches


class SpyScorer:
    model_name = "spy"

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def fit(self, batches) -> None:
        del batches

    def score_before_observe(self, batch: ModelBatch) -> np.ndarray:
        self.calls.append(("score", batch.timestamp))
        return np.full(len(batch.events.events), 0.5)

    def observe(self, batch: ModelBatch) -> None:
        self.calls.append(("observe", batch.timestamp))

    def reset_state(self) -> None:
        self.calls.clear()

    def save(self, path: Path) -> None:
        del path


def model_batches() -> tuple[ModelBatch, ...]:
    events = iter_auth_events(Path("data/fixtures/auth_small.txt"))
    return tuple(
        ModelBatch(batch, np.zeros((len(batch.events), 2), dtype=np.float64))
        for batch in group_atomic_batches(events)
    )


def test_replay_scores_before_observing_each_batch() -> None:
    scorer = SpyScorer()
    scores = replay_batches(scorer, model_batches())
    assert scores.shape == (6,)
    assert scorer.calls == [
        ("score", 10),
        ("observe", 10),
        ("score", 17),
        ("observe", 17),
        ("score", 20),
        ("observe", 20),
        ("score", 30),
        ("observe", 30),
        ("score", 40),
        ("observe", 40),
    ]


def test_model_batch_rejects_feature_row_mismatch() -> None:
    event_batch = EventBatch(model_batches()[0].events.events)
    with pytest.raises(ValueError, match="feature row"):
        ModelBatch(event_batch, np.zeros((2, 2)))


def test_replay_rejects_non_finite_score() -> None:
    class Broken(SpyScorer):
        def score_before_observe(self, batch: ModelBatch) -> np.ndarray:
            return np.full(len(batch.events.events), np.nan)

    with pytest.raises(ValueError, match="finite"):
        replay_batches(Broken(), model_batches())
