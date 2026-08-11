import numpy as np
import pytest

from latmove_tgn.evaluation.event_metrics import compute_event_metrics


def test_event_metrics_match_hand_calculation() -> None:
    metrics = compute_event_metrics(
        labels=np.array([1, 0, 1, 0]),
        scores=np.array([0.9, 0.8, 0.2, 0.1]),
        threshold=0.5,
    )
    assert (metrics.tp, metrics.fp, metrics.fn, metrics.tn) == (1, 1, 1, 1)
    assert metrics.precision == pytest.approx(0.5)
    assert metrics.recall == pytest.approx(0.5)
    assert metrics.f1 == pytest.approx(0.5)
    assert metrics.average_precision == pytest.approx(5 / 6)
    assert metrics.false_alerts_per_million == pytest.approx(500_000)


def test_event_metrics_reject_shape_mismatch() -> None:
    with pytest.raises(ValueError, match="same length"):
        compute_event_metrics(np.array([0, 1]), np.array([0.2]), 0.5)
