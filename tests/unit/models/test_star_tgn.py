from pathlib import Path

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch, replay_batches
from latmove_tgn.models.star_tgn import STARTGNScorer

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


def test_ablation_flags_and_signature_are_stable() -> None:
    batches = _chain()
    expected = STARTGNScorer.event_signature(batches)
    variants = (
        STARTGNScorer(seed=42, use_rps=False),
        STARTGNScorer(seed=42, use_rse=False),
        STARTGNScorer(seed=42, use_tpa=False),
        STARTGNScorer(seed=42, use_tim=False),
    )
    assert all(model.event_signature(batches) == expected for model in variants)
    assert STARTGNScorer(seed=42).ablation_flags == {
        "risk_propagation_state": True,
        "role_structure_encoder": True,
        "temporal_path_attention": True,
        "technique_invariant_masking": True,
    }
    assert variants[0].ablation_flags["risk_propagation_state"] is False


def test_tiny_training_loss_decreases() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=30, learning_rate=0.03)
    model.fit(_chain())
    assert model.training_losses[-1] < model.training_losses[0]


def test_scores_are_bounded_and_replay_is_deterministic() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=5, learning_rate=0.03)
    model.fit(_chain())
    first = replay_batches(model, _chain())
    model.reset_state()
    second = replay_batches(model, _chain())
    assert first.shape == (4,)
    assert np.all((first >= 0.0) & (first <= 1.0))
    assert np.array_equal(first, second)


def test_risk_propagation_taints_downstream_hosts() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1, learning_rate=0.03)
    model.fit(_chain())
    model.reset_state()
    first = _chain()[0]
    model.score_before_observe(first)
    assert model.risk == {}
    model.observe(first)
    destination = model.node_to_index["C2"]
    assert model.risk[destination] > 0.0
    assert (model.node_to_index["C1"], destination) in model.seen_pairs


def test_disabled_rps_keeps_no_risk_state() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1, use_rps=False)
    model.fit(_chain())
    assert model.risk == {}
    assert model.risk_time == {}


def test_role_code_reflects_structure() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1)
    model.fit(_chain())
    model.reset_state()
    for batch in _chain():
        model.observe(batch)
    hub = model.node_to_index["C2"]
    leaf = model.node_to_index["C4"]
    assert model._role_code(hub) != model._role_code(leaf)


def test_reset_state_clears_every_module() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1)
    model.fit(_chain())
    model.reset_state()
    assert model.memory == {}
    assert model.risk == {}
    assert model.risk_time == {}
    assert model.seen_pairs == set()
    assert model.source_targets == {}
    assert model.destination_sources == {}
    assert model.last_timestamp is None


def test_save_load_roundtrip_preserves_scores(tmp_path: Path) -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=5, learning_rate=0.03)
    model.fit(_chain())
    model.reset_state()
    for batch in _chain()[:2]:
        model.observe(batch)
    expected = np.asarray(model.score_before_observe(_chain()[2]), dtype=np.float64)
    checkpoint = tmp_path / "star_tgn.pt"
    model.save(checkpoint)
    restored = STARTGNScorer.load(checkpoint)
    actual = np.asarray(restored.score_before_observe(_chain()[2]), dtype=np.float64)
    assert np.allclose(expected, actual, atol=1e-6)
    assert restored.risk == {
        node: value for node, value in model.risk.items() if value > 0.0
    }
    assert restored.seen_pairs == model.seen_pairs
    assert restored.ablation_flags == model.ablation_flags


def test_out_of_order_batch_is_rejected() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1)
    model.fit(_chain())
    model.reset_state()
    model.observe(_chain()[1])
    try:
        model.score_before_observe(_chain()[0])
    except ValueError as error:
        assert "out of order" in str(error)
    else:  # pragma: no cover - explicit failure path
        raise AssertionError("out-of-order batch was not rejected")


def test_event_risk_is_past_only_and_novelty_aware() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1)
    model.fit(_chain())
    model.reset_state()
    first, second = _chain()[0], _chain()[1]
    before = model.event_risk(first)
    assert before.shape == (1, 3)
    assert before[0, 0] == 0.0
    assert before[0, 1] == 0.0
    assert before[0, 2] == 1.0
    assert model.risk == {}
    model.observe(first)
    during = model.event_risk(second)
    assert during[0, 0] > 0.0
    assert during[0, 2] == 1.0
    assert np.array_equal(during, model.event_risk(second))


def test_event_risk_disabled_rps_is_zero() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1, use_rps=False)
    model.fit(_chain())
    model.reset_state()
    assert (model.event_risk(_chain()[0]) == 0.0).all()
    assert model.host_risk() == {"C1": {"risk": 0.0, "updated_at": None},
                                 "C2": {"risk": 0.0, "updated_at": None},
                                 "C3": {"risk": 0.0, "updated_at": None},
                                 "C4": {"risk": 0.0, "updated_at": None}}


def test_host_risk_snapshot_tracks_taint() -> None:
    model = STARTGNScorer(seed=42, hidden_dim=8, epochs=1)
    model.fit(_chain())
    model.reset_state()
    model.observe(_chain()[0])
    snapshot = model.host_risk()
    assert snapshot["C2"]["risk"] > 0.0
    assert snapshot["C2"]["updated_at"] == 1
    assert snapshot["C1"] == {"risk": 0.0, "updated_at": 1}
