"""Validation-only alert threshold selection."""

from math import ceil

import numpy as np
from numpy.typing import NDArray


def select_threshold_for_alert_budget(
    validation_scores: NDArray[np.float64],
    budget_per_million: int,
) -> float:
    """Select the kth-largest validation score for an analyst alert budget."""

    scores = np.asarray(validation_scores, dtype=np.float64)
    if scores.ndim != 1 or scores.size == 0:
        raise ValueError("validation_scores must be a non-empty vector")
    if not np.isfinite(scores).all() or ((scores < 0.0) | (scores > 1.0)).any():
        raise ValueError("validation scores must be finite and in [0, 1]")
    if not 1 <= budget_per_million <= 1_000_000:
        raise ValueError("budget_per_million must be in [1, 1_000_000]")
    alert_count = min(
        scores.size,
        max(1, ceil(scores.size * budget_per_million / 1_000_000)),
    )
    descending = np.sort(scores)[::-1]
    return float(descending[alert_count - 1])
