from pathlib import Path

import numpy as np

from latmove_tgn.models import graphsage
from latmove_tgn.models.graphsage import GraphSAGELinkScorer
from tests.unit.models.neural_helpers import neural_batches, with_label


def test_graphsage_overfits_static_training_graph() -> None:
    batches = neural_batches()
    scorer = GraphSAGELinkScorer(
        seed=42,
        hidden_dim=8,
        epochs=30,
        learning_rate=0.05,
    )
    scorer.fit(batches)
    assert scorer.training_losses[-1] < scorer.training_losses[0]
    scores = np.concatenate(
        [scorer.score_before_observe(batch) for batch in batches]
    )
    assert scores.shape == (4,)
    assert np.isfinite(scores).all()
    assert ((scores >= 0.0) & (scores <= 1.0)).all()


def test_graphsage_ignores_labels_and_reloads(tmp_path: Path) -> None:
    batches = neural_batches()
    scorer = GraphSAGELinkScorer(seed=9, hidden_dim=8, epochs=10)
    scorer.fit(batches)
    expected = scorer.score_before_observe(batches[0])
    labelled = scorer.score_before_observe(with_label(batches[0], 1))
    np.testing.assert_allclose(labelled, expected)
    checkpoint = tmp_path / "graphsage.pt"
    scorer.save(checkpoint)
    loaded = GraphSAGELinkScorer.load(checkpoint)
    np.testing.assert_allclose(loaded.score_before_observe(batches[0]), expected)


def test_graphsage_static_negatives_exclude_every_true_directed_training_edge() -> None:
    directed_edges = ((1, 2), (1, 3), (2, 4))

    negatives = graphsage._static_negative_pairs(directed_edges, (1, 2, 3, 4))

    assert negatives == ((1, 4), (1, 4), (2, 1))
    assert not set(negatives).intersection(directed_edges)
