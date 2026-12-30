"""Deterministic checks only: these tests perform no model training."""
import numpy as np
import pytest

from latmove_tgn.models.hybrid_state import EmpiricalReference, SelectiveRiskState


def test_constant_reference_does_not_seed_every_event():
    ref = EmpiricalReference.from_scores(np.full(100, 0.4))
    assert ref.percentiles(np.array([0.4]))[0] == 0.5
    risk = SelectiveRiskState(ref, ref)
    assert risk.evidence(np.array([0.4]), np.array([0.4]))[0] == 0


def test_both_experts_must_exceed_training_tail():
    ref = EmpiricalReference.from_scores(np.linspace(0, 1, 101))
    risk = SelectiveRiskState(ref, ref)
    s = risk.evidence(np.array([1.1, 1.1, 0.1]), np.array([1.1, 0.1, 1.1]))
    np.testing.assert_allclose(s, [1, 0, 0])


def test_atomic_updates_prevent_same_timestamp_chain_cascade():
    state = SelectiveRiskState()
    state.commit(10, [('A', 'B'), ('B', 'C')], np.array([1., .1]))
    assert state.value('B', 10) == 1
    assert state.value('C', 10) == .1
    reverse = SelectiveRiskState()
    reverse.commit(10, [('B', 'C'), ('A', 'B')], np.array([.1, 1.]))
    assert reverse.snapshot() == state.snapshot()
    state.commit(11, [('B', 'D'), ('B', 'E')], np.array([.25, 0.]))
    assert state.value('D', 11) == pytest.approx(.8 * np.exp(-1 / 1800))
    assert state.value('E', 11) == 0


def test_risk_bounded_decay_and_checkpoint_roundtrip():
    state = SelectiveRiskState()
    state.commit(0, [('A', 'B')], np.array([1.]))
    assert state.value('B', 1800) == pytest.approx(np.exp(-1))
    restored = SelectiveRiskState.from_state_dict(state.state_dict())
    assert restored.snapshot() == state.snapshot()
    assert restored.value('unseen', 1800) == 0
    with pytest.raises(ValueError):
        state.commit(0, [('B', 'C')], np.array([1.]))
    with pytest.raises(ValueError):
        state.commit(1, [('B', 'C')], np.array([1.5]))
