import importlib

import numpy as np
import pytest


def module():
    return importlib.import_module("scripts.shadow_publication")


def test_tied_scores_give_same_ap_and_strict_cutoff_excludes_entire_tie():
    fn = module().measures
    y = np.array([1, 0, 1, 0])
    s = np.array([.9, .9, .2, .1])
    out = fn(y, s, .9, "strict")
    assert out["average_precision"] == pytest.approx(7/12)
    assert (out["matches"], out["unmatched"], out["misses"]) == (0, 0, 2)
    inc = fn(y[[1, 0, 2, 3]], s[[1, 0, 2, 3]], .9, "inclusive")
    assert inc["average_precision"] == out["average_precision"]
    assert (inc["matches"], inc["unmatched"], inc["alerts"]) == (1, 1, 2)


def test_without_positive_annotations_ap_and_recall_are_undefined():
    out = module().measures(np.array([0, 0]), np.array([.9, .1]), .5, "strict")
    assert out["average_precision"] is None and out["recall"] is None
    assert out["alerts"] == out["unmatched"] == 1


@pytest.mark.parametrize("labels,scores,rule", [
    ([1, -1], [.5, .4], "strict"), ([1, 0], [.5, float("nan")], "inclusive"),
    ([1], [.5, .4], "strict"), ([1], [.1], "guess"),
])
def test_invalid_inputs_cannot_be_published(labels, scores, rule):
    with pytest.raises(ValueError):
        module().measures(np.array(labels), np.array(scores), .4, rule)
