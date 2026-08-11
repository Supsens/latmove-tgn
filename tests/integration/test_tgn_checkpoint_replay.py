from dataclasses import replace
from pathlib import Path

import numpy as np

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.tgn import TGNScorer
from tests.unit.models.neural_helpers import neural_batches


def test_tgn_checkpoint_reproduces_next_score_and_ignores_label(
    tmp_path: Path,
) -> None:
    batches = neural_batches()
    model = TGNScorer(seed=7, hidden_dim=8, epochs=5)
    model.fit(batches)
    model.reset_state()
    model.observe(batches[0])
    checkpoint = tmp_path / "tgn.pt"
    model.save(checkpoint)
    expected = model.score_before_observe(batches[1])

    labelled_event = replace(batches[1].events.events[0], label=1)
    labelled_batch = ModelBatch(
        EventBatch((labelled_event,)),
        batches[1].features.copy(),
    )
    loaded = TGNScorer.load(checkpoint)
    np.testing.assert_allclose(
        loaded.score_before_observe(labelled_batch),
        expected,
        rtol=1e-6,
        atol=1e-6,
    )
