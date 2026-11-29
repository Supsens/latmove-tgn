import pytest

from latmove_tgn.contracts import AlertEdge, GroundTruthPath, SuspiciousPath
from latmove_tgn.evaluation.path_metrics import compute_path_metrics


def predicted_path() -> SuspiciousPath:
    return SuspiciousPath(
        path_id="predicted",
        edges=(
            AlertEdge("e1", 10, "A", "B", 0.9, 0.7),
            AlertEdge("e2", 20, "B", "C", 0.8, 0.7),
            AlertEdge("e4", 30, "C", "X", 0.75, 0.7),
        ),
        score=0.81,
        aggregation="geometric_mean",
    )


def test_path_metrics_match_hand_calculation() -> None:
    truth = GroundTruthPath(
        path_id="true",
        scenario_id="scenario-1",
        technique="WinRM",
        event_ids=("e1", "e2", "e3"),
        start_time=10,
    )
    metrics = compute_path_metrics((predicted_path(),), (truth,))
    assert metrics.available
    assert metrics.true_edge_coverage == pytest.approx(2 / 3)
    assert metrics.predicted_path_precision == pytest.approx(2 / 3)
    assert metrics.exact_path_recovery == pytest.approx(0.0)
    assert metrics.scenario_detection_rate == pytest.approx(1.0)
    assert metrics.first_alert_delay_seconds == pytest.approx(0.0)


def test_unavailable_ground_truth_is_not_reported_as_zero() -> None:
    metrics = compute_path_metrics((predicted_path(),), ())
    assert not metrics.available
    assert metrics.true_edge_coverage is None
    assert metrics.exact_path_recovery is None
