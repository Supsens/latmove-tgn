from pathlib import Path

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.rarity import PairRarityScorer


def batch(event_id: int, timestamp: int, label: int = 0) -> ModelBatch:
    event = AuthEvent(
        event_id,
        timestamp,
        "U1",
        "C1",
        "C2",
        "NTLM",
        "Network",
        True,
        label,
    )
    return ModelBatch(EventBatch((event,)), np.zeros((1, 1)))


def test_rarity_scores_before_incrementing_pair_count() -> None:
    scorer = PairRarityScorer()
    first = batch(1, 10)
    second = batch(2, 20)
    assert scorer.score_before_observe(first).tolist() == [1.0]
    scorer.observe(first)
    assert scorer.score_before_observe(second).tolist() == [0.5]
    scorer.observe(second)
    assert scorer.score_before_observe(batch(3, 30)).tolist() == [1 / 3]


def test_labels_cannot_change_rarity_scores() -> None:
    assert PairRarityScorer().score_before_observe(batch(1, 10, 0)).tolist() == [1.0]
    assert PairRarityScorer().score_before_observe(batch(1, 10, 1)).tolist() == [1.0]


def test_rarity_checkpoint_and_reset_are_deterministic(tmp_path: Path) -> None:
    scorer = PairRarityScorer()
    first = batch(1, 10)
    scorer.observe(first)
    checkpoint = tmp_path / "rarity.json"
    scorer.save(checkpoint)
    loaded = PairRarityScorer.load(checkpoint)
    assert loaded.score_before_observe(batch(2, 20)).tolist() == [0.5]
    loaded.reset_state()
    assert loaded.score_before_observe(batch(2, 20)).tolist() == [1.0]
