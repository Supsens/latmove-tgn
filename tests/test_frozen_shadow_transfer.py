import importlib

import numpy as np
import pytest


def test_rank_keeps_ties_and_never_assigns_rank_without_both_classes():
    m = importlib.import_module("scripts.frozen_shadow_models")
    assert m.ranks({"a": .4, "b": .7, "c": .7, "d": .3}) == {"a": 3, "b": 1, "c": 1, "d": 4}
    assert m.ranks({"a": None, "b": None}) == {"a": None, "b": None}


def test_independently_replayed_model_fails_gate_if_decisions_change_despite_tiny_delta():
    m = importlib.import_module("scripts.frozen_shadow_models")
    with pytest.raises(ValueError):
        m.check_parity(np.array([.5]), np.array([.5-1e-9]), .5, "inclusive")
    m.check_parity(np.array([.7, .5]), np.array([.7, .5]), .5, "strict")
