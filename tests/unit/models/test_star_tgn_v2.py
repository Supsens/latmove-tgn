from pathlib import Path

import numpy as np
import pytest
import torch

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch, replay_batches
from latmove_tgn.models.star_tgn_v2 import STARTGNV2Scorer, _GradientReversal

FEATURE_DIM = 11


def _batch(
    event_id: int,
    timestamp: int,
    source: str,
    destination: str,
) -> ModelBatch:
    event = AuthEvent(
        event_id=event_id,
        timestamp=timestamp,
        source_user="U1",
        source_host=source,
        destination_host=destination,
        authentication_type="NTLM",
        logon_type="Network",
        success=True,
        label=0,
    )
    features = np.zeros((1, FEATURE_DIM), dtype=np.float64)
    features[0, 0] = float(event_id)
    return ModelBatch(EventBatch((event,)), features)


def _chain() -> tuple[ModelBatch, ...]:
    return (
        _batch(1, 1, "C1", "C2"),
        _batch(2, 2, "C2", "C3"),
        _batch(3, 3, "C3", "C4"),
        _batch(4, 4, "C1", "C3"),
    )


def fitted_v2(epochs: int = 3) -> STARTGNV2Scorer:
    model = STARTGNV2Scorer(
        seed=42,
        hidden_dim=8,
        epochs=epochs,
        learning_rate=0.03,
        neighbor_limit=4,
    )
    model.fit(_chain())
    return model


def test_ablation_flags_include_v2_mechanisms() -> None:
    model = STARTGNV2Scorer(seed=42)
    flags = model.ablation_flags
    assert flags["hard_negatives"] is True
    assert flags["gradient_reversal_technique_invariance"] is True
    assert flags["risk_gate"] is True
    assert flags["risk_propagation_state"] is True
    assert flags["temporal_path_attention"] is True


def test_gradient_reversal_flips_the_gradient_sign() -> None:
    inputs = torch.tensor([1.0, 2.0], requires_grad=True)
    reversed_inputs = _GradientReversal.apply(inputs, 0.5)
    reversed_inputs.sum().backward()
    assert inputs.grad is not None
    assert torch.allclose(inputs.grad, torch.tensor([-0.5, -0.5]))
    zero_inputs = torch.tensor([1.0], requires_grad=True)
    _GradientReversal.apply(zero_inputs, 0.0).sum().backward()
    assert zero_inputs.grad is not None
    assert torch.allclose(zero_inputs.grad, torch.tensor([0.0]))


def test_tiny_training_loss_decreases() -> None:
    model = STARTGNV2Scorer(
        seed=42,
        hidden_dim=8,
        epochs=30,
        learning_rate=0.03,
    )
    model.fit(_chain())
    assert model.training_losses[-1] < model.training_losses[0]


def test_scores_are_bounded_and_replay_is_deterministic() -> None:
    model = fitted_v2(epochs=2)
    model.reset_state()
    first = replay_batches(model, _chain())
    model.reset_state()
    second = replay_batches(model, _chain())
    assert first.shape == (4,)
    assert np.all((first >= 0.0) & (first <= 1.0))
    assert np.array_equal(first, second)


def test_risk_gate_raises_scores_for_tainted_endpoints() -> None:
    model = fitted_v2(epochs=2)
    batch = _chain()[0]
    network = model._v2_network()

    model.reset_state()
    network.risk_gate_raw.data = torch.tensor(-50.0)
    ungated = model.score_before_observe(batch)

    model.reset_state()
    network.risk_gate_raw.data = torch.tensor(10.0)
    source_index = model.node_to_index["C1"]
    model.risk[source_index] = 1.0
    model.risk_time[source_index] = 0
    gated = model.score_before_observe(batch)

    assert gated[0] > ungated[0]
    assert np.isfinite(gated).all()


def test_disabled_risk_gate_matches_zero_gate() -> None:
    model = fitted_v2(epochs=2)
    network = model._v2_network()
    batch = _chain()[0]
    source_index = model.node_to_index["C1"]

    model.reset_state()
    network.risk_gate_raw.data = torch.tensor(-50.0)
    model.risk[source_index] = 1.0
    model.risk_time[source_index] = 0
    zero_gate = model.score_before_observe(batch)

    model.reset_state()
    model.use_risk_gate = False
    model.risk[source_index] = 1.0
    model.risk_time[source_index] = 0
    disabled = model.score_before_observe(batch)

    assert np.allclose(zero_gate, disabled, atol=1e-6)


def test_save_load_roundtrip_preserves_scores_and_flags(tmp_path: Path) -> None:
    model = fitted_v2(epochs=2)
    model.reset_state()
    model.observe(_chain()[0])
    expected = model.score_before_observe(_chain()[1])
    checkpoint = tmp_path / "star_tgn_v2.pt"
    model.save(checkpoint)
    restored = STARTGNV2Scorer.load(checkpoint)
    actual = restored.score_before_observe(_chain()[1])
    assert np.allclose(expected, actual, atol=1e-6)
    assert restored.ablation_flags == model.ablation_flags
    assert restored.hard_negative_rate == model.hard_negative_rate
    assert restored.grl_weight == model.grl_weight
    assert restored.use_grl is True
    assert restored.use_risk_gate is True


def test_invalid_knobs_are_rejected() -> None:
    with pytest.raises(ValueError, match="hard negative rate"):
        STARTGNV2Scorer(seed=42, hard_negative_rate=1.5)
    with pytest.raises(ValueError, match="GRL"):
        STARTGNV2Scorer(seed=42, grl_weight=-0.1)
