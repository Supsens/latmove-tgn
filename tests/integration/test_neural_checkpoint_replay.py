from pathlib import Path

import numpy as np
import pytest

from latmove_tgn.models.graphsage import GraphSAGELinkScorer
from latmove_tgn.models.gru import GRULinkScorer
from tests.unit.models.neural_helpers import neural_batches


@pytest.mark.parametrize("model_name", ["gru", "graphsage"])
def test_neural_checkpoint_reproduces_next_score(
    model_name: str,
    tmp_path: Path,
) -> None:
    batches = neural_batches()
    if model_name == "gru":
        scorer = GRULinkScorer(seed=42, hidden_dim=8, epochs=5)
    else:
        scorer = GraphSAGELinkScorer(seed=42, hidden_dim=8, epochs=5)
    scorer.fit(batches)
    scorer.reset_state()
    scorer.observe(batches[0])
    path = tmp_path / f"{model_name}.pt"
    scorer.save(path)
    expected = scorer.score_before_observe(batches[1])
    loaded = type(scorer).load(path)
    np.testing.assert_allclose(
        loaded.score_before_observe(batches[1]),
        expected,
        rtol=1e-6,
        atol=1e-6,
    )
