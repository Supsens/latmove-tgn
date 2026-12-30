"""Cloud-only training acceptance tests. Never run these on the laptop."""
import os
import platform
import numpy as np
import pytest
import torch

from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer, network_fingerprint
from latmove_tgn.models.tgn_attn import TGAttentionScorer
from latmove_tgn.training.hybrid_trainer import train_temporal_expert, TrainingInterrupted
from tests.unit.models.neural_helpers import neural_batches

pytestmark = pytest.mark.skipif(platform.system() != 'Linux' or os.getenv('STAR_TGN_CLOUD') != '1', reason='cloud training only')


def test_interrupted_optimizer_resume_matches_uninterrupted(tmp_path):
    batches = neural_batches()
    a = TGAttentionScorer(42,hidden_dim=8,epochs=2,learning_rate=.001)
    train_temporal_expert(a,batches,(),tmp_path/'full',checkpoint_every=1)
    b = TGAttentionScorer(42,hidden_dim=8,epochs=2,learning_rate=.001)
    with pytest.raises(TrainingInterrupted):
        train_temporal_expert(b,batches,(),tmp_path/'resume',checkpoint_every=1,interrupt_after_steps=1)
    c = TGAttentionScorer(42,hidden_dim=8,epochs=2,learning_rate=.001)
    train_temporal_expert(c,batches,(),tmp_path/'resume',checkpoint_every=1)
    assert network_fingerprint(a.network) == network_fingerprint(c.network)


def test_hybrid_learns_and_preserves_expert_weights(tmp_path):
    batches = neural_batches()
    model = STARTGNHybridScorer(42,hidden_dim=8,epochs=2)
    model.fit_with_validation(batches,(),tmp_path/'hybrid')
    assert len(model.training_losses) > 0
    assert model.expert_identities['graph'] == network_fingerprint(model.graph.network)
    assert model.expert_identities['sequence'] == network_fingerprint(model.sequence.network)
    assert any(torch.count_nonzero(p).item() for p in model.head[-1].parameters())
    model.reset_state()
    before = model.score_before_observe(batches[0])
    model.save(tmp_path/'hybrid.pt')
    np.testing.assert_allclose(STARTGNHybridScorer.load(tmp_path/'hybrid.pt').score_before_observe(batches[0]),before)
