from pathlib import Path

import numpy as np
import pytest
import torch

from latmove_tgn.models.base import replay_batches
from latmove_tgn.models.tgn_attn import TGAttentionScorer, _TGAttentionNetwork
from tests.unit.models.neural_helpers import neural_batches


def fitted_attn(epochs: int = 3, num_heads: int = 2) -> TGAttentionScorer:
    model = TGAttentionScorer(
        seed=42,
        hidden_dim=8,
        epochs=epochs,
        learning_rate=0.03,
        neighbor_limit=4,
        num_heads=num_heads,
    )
    model.fit(neural_batches())
    return model


def test_attention_pooling_differs_from_mean_pool() -> None:
    torch.manual_seed(42)
    network = _TGAttentionNetwork(feature_dim=2, hidden_dim=8, num_heads=2)
    memories = torch.randn(3, 8)
    endpoint = torch.randn(8)
    attended = network.attend(memories, endpoint)
    assert attended.shape == (8,)
    assert attended.shape == memories.mean(dim=0).shape
    assert not torch.allclose(attended, memories.mean(dim=0))


def test_equal_keys_pool_to_the_projected_uniform_value() -> None:
    torch.manual_seed(42)
    network = _TGAttentionNetwork(feature_dim=2, hidden_dim=8, num_heads=2)
    row = torch.randn(8)
    memories = row.reshape(1, 8).repeat(4, 1)
    endpoint = torch.randn(8)
    attended = network.attend(memories, endpoint)
    expected = network.value_projection(row)
    assert torch.allclose(attended, expected, atol=1e-6)


def test_scores_are_finite_and_context_dependent() -> None:
    model = fitted_attn(epochs=3)
    model.reset_state()
    scores = replay_batches(model, neural_batches())
    assert np.isfinite(scores).all()
    assert scores.min() >= 0.0 and scores.max() <= 1.0
    assert float(np.var(scores)) > 0.0


def test_replay_does_not_change_learned_weights() -> None:
    model = fitted_attn()
    model.reset_state()
    before = model.parameter_fingerprint()
    replay_batches(model, neural_batches())
    assert model.parameter_fingerprint() == before


def test_future_batches_cannot_change_prefix_scores() -> None:
    model = fitted_attn()
    path = Path("artifacts/test-tgn-attn-prefix.pt")
    try:
        model.save(path)
        prefix_model = TGAttentionScorer.load(path)
        full_model = TGAttentionScorer.load(path)
        prefix = replay_batches(prefix_model, neural_batches()[:2])
        full = replay_batches(full_model, neural_batches())
        np.testing.assert_allclose(prefix, full[:2], rtol=1e-6, atol=1e-6)
    finally:
        path.unlink(missing_ok=True)


def test_checkpoint_roundtrip_restores_attention_state(tmp_path) -> None:
    model = fitted_attn(epochs=2)
    checkpoint = tmp_path / "tgn-attn.pt"
    model.save(checkpoint)
    loaded = TGAttentionScorer.load(checkpoint)
    assert loaded.num_heads == model.num_heads
    assert loaded.parameter_fingerprint() == model.parameter_fingerprint()
    model.reset_state()
    loaded.reset_state()
    model.observe(neural_batches()[0])
    loaded.observe(neural_batches()[0])
    assert loaded.memory_snapshot() == model.memory_snapshot()


def test_num_heads_must_be_positive_and_divide_hidden_dim() -> None:
    with pytest.raises(ValueError, match="num_heads"):
        TGAttentionScorer(seed=42, hidden_dim=8, num_heads=3)
    with pytest.raises(ValueError, match="num_heads"):
        TGAttentionScorer(seed=42, hidden_dim=8, num_heads=0)


def test_attention_modules_receive_temporal_loss_gradients() -> None:
    model = TGAttentionScorer(
        seed=42,
        hidden_dim=8,
        epochs=1,
        learning_rate=0.03,
        num_heads=2,
    )
    model.fit(neural_batches())
    assert model.network is not None
    query_gradient = model.network.query_projection.weight.grad
    key_gradient = model.network.key_projection.weight.grad
    value_gradient = model.network.value_projection.weight.grad
    assert query_gradient is not None
    assert key_gradient is not None
    assert value_gradient is not None
    assert float(query_gradient.norm()) > 0.0
    assert float(key_gradient.norm()) > 0.0
    assert float(value_gradient.norm()) > 0.0
