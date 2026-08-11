"""Validation-only alert threshold selection and shared alert decisions."""

from typing import Literal

import numpy as np
from numpy.typing import NDArray

from latmove_tgn.contracts import AlertThresholdRule


def _validated_scores(scores: NDArray[np.float64], name: str) -> NDArray[np.float64]:
    values = np.asarray(scores, dtype=np.float64)
    if values.ndim != 1 or values.size == 0:
        raise ValueError(f"{name} must be a non-empty vector")
    if not np.isfinite(values).all() or ((values < 0.0) | (values > 1.0)).any():
        raise ValueError(f"{name.replace('_', ' ')} must be finite and in [0, 1]")
    return values


def apply_alert_threshold(
    scores: NDArray[np.float64],
    rule: AlertThresholdRule,
) -> NDArray[np.bool_]:
    """Apply the one recorded inclusive/strict alert decision rule."""

    values = _validated_scores(scores, "scores")
    if rule.threshold_semantics == "inclusive":
        return values >= rule.threshold
    return values > rule.threshold


def select_threshold_for_alert_budget(
    validation_scores: NDArray[np.float64],
    budget_per_million: int,
) -> AlertThresholdRule:
    """Select a rule that never exceeds the configured validation alert target."""

    scores = _validated_scores(validation_scores, "validation_scores")
    if not 1 <= budget_per_million <= 1_000_000:
        raise ValueError("budget_per_million must be in [1, 1_000_000]")
    target_count = min(scores.size, scores.size * budget_per_million // 1_000_000)
    if target_count == 0:
        return AlertThresholdRule(
            configured_budget_per_million=budget_per_million,
            validation_event_count=int(scores.size),
            target_alert_count=0,
            achieved_alert_count=0,
            achieved_validation_alerts_per_million=0.0,
            threshold=1.0,
            threshold_semantics="strict",
        )
    descending = np.sort(scores)[::-1]
    threshold = float(descending[target_count - 1])
    inclusive_count = int(np.count_nonzero(scores >= threshold))
    semantics: Literal["inclusive", "strict"] = (
        "inclusive" if inclusive_count <= target_count else "strict"
    )
    achieved_count = int(
        np.count_nonzero(scores >= threshold if semantics == "inclusive" else scores > threshold)
    )
    return AlertThresholdRule(
        configured_budget_per_million=budget_per_million,
        validation_event_count=int(scores.size),
        target_alert_count=int(target_count),
        achieved_alert_count=achieved_count,
        achieved_validation_alerts_per_million=(
            achieved_count * 1_000_000.0 / scores.size
        ),
        threshold=threshold,
        threshold_semantics=semantics,
    )
