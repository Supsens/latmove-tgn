"""Event-level metrics for rare malicious authentication events."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score, precision_recall_curve

from latmove_tgn.contracts import AlertThresholdRule
from latmove_tgn.evaluation.thresholds import apply_alert_threshold


@dataclass(frozen=True, slots=True)
class EventMetrics:
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float
    recall: float
    f1: float
    average_precision: float
    false_alerts_per_million: float
    detection_delay_seconds: float | None
    pr_precision: tuple[float, ...]
    pr_recall: tuple[float, ...]
    pr_thresholds: tuple[float, ...]


def compute_event_metrics(
    labels: NDArray[np.int_],
    scores: NDArray[np.float64],
    threshold_rule: AlertThresholdRule,
    timestamps: NDArray[np.int_] | None = None,
) -> EventMetrics:
    """Compute hand-checkable imbalanced classification metrics."""

    labels_array = np.asarray(labels, dtype=np.int64)
    scores_array = np.asarray(scores, dtype=np.float64)
    if labels_array.ndim != 1 or scores_array.ndim != 1:
        raise ValueError("labels and scores must be vectors")
    if labels_array.size != scores_array.size:
        raise ValueError("labels and scores must have the same length")
    if labels_array.size == 0:
        raise ValueError("labels and scores must not be empty")
    if not np.isin(labels_array, (0, 1)).all():
        raise ValueError("labels must contain only 0 and 1")
    if not np.isfinite(scores_array).all():
        raise ValueError("scores must be finite")
    predicted = apply_alert_threshold(scores_array, threshold_rule)
    positive = labels_array == 1
    negative = ~positive
    tp = int(np.sum(predicted & positive))
    fp = int(np.sum(predicted & negative))
    fn = int(np.sum(~predicted & positive))
    tn = int(np.sum(~predicted & negative))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    benign_count = int(np.sum(negative))
    false_alerts = fp * 1_000_000 / benign_count if benign_count else 0.0
    average_precision = (
        float(average_precision_score(labels_array, scores_array))
        if positive.any()
        else 0.0
    )
    pr_precision, pr_recall, pr_thresholds = precision_recall_curve(
        labels_array,
        scores_array,
    )

    delay: float | None = None
    if timestamps is not None:
        timestamp_array = np.asarray(timestamps, dtype=np.int64)
        if timestamp_array.shape != labels_array.shape:
            raise ValueError("timestamps must have the same length as labels")
        malicious_times = timestamp_array[positive]
        alerted_malicious_times = timestamp_array[positive & predicted]
        if malicious_times.size and alerted_malicious_times.size:
            delay = float(
                np.min(alerted_malicious_times) - np.min(malicious_times)
            )

    return EventMetrics(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=precision,
        recall=recall,
        f1=f1,
        average_precision=average_precision,
        false_alerts_per_million=false_alerts,
        detection_delay_seconds=delay,
        pr_precision=tuple(float(value) for value in pr_precision),
        pr_recall=tuple(float(value) for value in pr_recall),
        pr_thresholds=tuple(float(value) for value in pr_thresholds),
    )
