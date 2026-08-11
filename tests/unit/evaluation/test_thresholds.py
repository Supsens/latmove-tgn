from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)


def test_alert_budget_selects_kth_largest_validation_score() -> None:
    scores = np.array([0.1, 0.9, 0.4, 0.8])
    rule = select_threshold_for_alert_budget(scores, 500_000)

    assert rule.threshold == pytest.approx(0.8)
    assert rule.threshold_semantics == "inclusive"
    assert rule.target_alert_count == 2
    assert rule.achieved_alert_count == 2
    assert rule.achieved_validation_alerts_per_million == pytest.approx(500_000)
    assert apply_alert_threshold(scores, rule).tolist() == [False, True, False, True]


def test_sub_resolution_budget_selects_strict_rule_with_zero_alerts() -> None:
    scores = np.array([0.1, 0.9, 0.4, 0.8])

    rule = select_threshold_for_alert_budget(scores, 10)

    assert rule.threshold == 1.0
    assert rule.threshold_semantics == "strict"
    assert rule.target_alert_count == 0
    assert rule.achieved_alert_count == 0
    assert rule.achieved_validation_alerts_per_million == 0.0
    assert not apply_alert_threshold(scores, rule).any()


def test_tied_kth_score_uses_strict_rule_to_avoid_exceeding_target() -> None:
    scores = np.array([0.9, 0.9, 0.8, 0.1])

    rule = select_threshold_for_alert_budget(scores, 250_000)

    assert rule.threshold == pytest.approx(0.9)
    assert rule.threshold_semantics == "strict"
    assert rule.target_alert_count == 1
    assert rule.achieved_alert_count == 0
    assert not apply_alert_threshold(scores, rule).any()


def test_threshold_rule_is_immutable() -> None:
    rule = select_threshold_for_alert_budget(np.array([0.9, 0.8]), 500_000)

    with pytest.raises(FrozenInstanceError):
        rule.threshold = 0.1  # type: ignore[misc]


def test_threshold_rejects_invalid_scores() -> None:
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        select_threshold_for_alert_budget(np.array([1.2]), 100)
