import numpy as np
import pytest

from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget


def test_alert_budget_selects_kth_largest_validation_score() -> None:
    scores = np.array([0.1, 0.9, 0.4, 0.8])
    assert select_threshold_for_alert_budget(scores, 250_000) == pytest.approx(0.9)
    assert select_threshold_for_alert_budget(scores, 500_000) == pytest.approx(0.8)


def test_threshold_rejects_invalid_scores() -> None:
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        select_threshold_for_alert_budget(np.array([1.2]), 100)
