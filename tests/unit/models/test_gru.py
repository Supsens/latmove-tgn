from pathlib import Path

import numpy as np

from latmove_tgn.models.gru import GRULinkScorer
from tests.unit.models.neural_helpers import neural_batches, with_label


def test_gru_overfits_tiny_temporal_links_and_returns_finite_scores() -> None:
    batches = neural_batches()
    scorer = GRULinkScorer(seed=42, hidden_dim=8, epochs=30, learning_rate=0.05)
    scorer.fit(batches)
    assert scorer.training_losses[-1] < scorer.training_losses[0]
    scorer.reset_state()
    scores = []
    for batch in batches:
        scores.extend(scorer.score_before_observe(batch))
        scorer.observe(batch)
    assert len(scores) == 4
    assert np.isfinite(scores).all()
    assert ((np.asarray(scores) >= 0.0) & (np.asarray(scores) <= 1.0)).all()


def test_gru_recurrent_cell_receives_temporal_loss_gradient() -> None:
    scorer = GRULinkScorer(seed=42, hidden_dim=8, epochs=1, learning_rate=0.05)
    scorer.fit(neural_batches())

    assert scorer.network is not None
    recurrent_gradient = scorer.network.gru.weight_ih.grad
    assert recurrent_gradient is not None
    assert float(recurrent_gradient.norm()) > 0.0


def test_gru_scores_ignore_labels_and_checkpoint_online_state(tmp_path: Path) -> None:
    batches = neural_batches()
    scorer = GRULinkScorer(seed=7, hidden_dim=8, epochs=10, learning_rate=0.05)
    scorer.fit(batches)
    scorer.reset_state()
    scorer.observe(batches[0])
    checkpoint = tmp_path / "gru.pt"
    scorer.save(checkpoint)
    expected = scorer.score_before_observe(batches[1])
    loaded = GRULinkScorer.load(checkpoint)
    actual = loaded.score_before_observe(with_label(batches[1], 1))
    np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6)
