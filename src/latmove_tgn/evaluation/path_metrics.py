"""Path-level metrics available only with complete scenario ground truth."""

from dataclasses import dataclass

from latmove_tgn.contracts import GroundTruthPath, SuspiciousPath


@dataclass(frozen=True, slots=True)
class PathMetrics:
    available: bool
    scenario_detection_rate: float | None
    true_edge_coverage: float | None
    predicted_path_precision: float | None
    exact_path_recovery: float | None
    first_alert_delay_seconds: float | None
    unseen_technique_recall: float | None


def compute_path_metrics(
    predicted: tuple[SuspiciousPath, ...],
    truth: tuple[GroundTruthPath, ...],
    held_out_technique: str | None = None,
) -> PathMetrics:
    """Compare predicted path event IDs with scenario-labelled true paths."""

    if not truth:
        return PathMetrics(False, None, None, None, None, None, None)
    predicted_ids = {
        event_id for path in predicted for event_id in path.event_ids
    }
    true_ids = {event_id for path in truth for event_id in path.event_ids}
    intersection = predicted_ids & true_ids
    coverage = len(intersection) / len(true_ids)
    precision = (
        len(intersection) / len(predicted_ids) if predicted_ids else 0.0
    )
    exact_count = sum(
        any(path.event_ids == true_path.event_ids for path in predicted)
        for true_path in truth
    )
    detected_count = sum(
        bool(set(true_path.event_ids) & predicted_ids) for true_path in truth
    )
    alert_times = {
        edge.event_id: edge.timestamp
        for path in predicted
        for edge in path.edges
    }
    delays = [
        min(alert_times[event_id] for event_id in path.event_ids if event_id in alert_times)
        - path.start_time
        for path in truth
        if set(path.event_ids) & alert_times.keys()
    ]
    unseen: float | None = None
    if held_out_technique is not None:
        held_out = [
            path for path in truth if path.technique == held_out_technique
        ]
        unseen = (
            sum(bool(set(path.event_ids) & predicted_ids) for path in held_out)
            / len(held_out)
            if held_out
            else None
        )
    return PathMetrics(
        available=True,
        scenario_detection_rate=detected_count / len(truth),
        true_edge_coverage=coverage,
        predicted_path_precision=precision,
        exact_path_recovery=exact_count / len(truth),
        first_alert_delay_seconds=sum(delays) / len(delays) if delays else None,
        unseen_technique_recall=unseen,
    )
