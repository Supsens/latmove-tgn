"""Transparent suspicious-path score aggregations."""

import math
from collections.abc import Sequence


def _validate(scores: Sequence[float]) -> None:
    if not scores:
        raise ValueError("path scores must not be empty")
    if any(not math.isfinite(score) for score in scores):
        raise ValueError("path scores must be finite")
    if any(score < 0.0 or score > 1.0 for score in scores):
        raise ValueError("path scores must be in [0, 1]")


def geometric_path_score(scores: Sequence[float]) -> float:
    _validate(scores)
    return math.exp(
        sum(math.log(max(score, 1e-12)) for score in scores) / len(scores)
    )


def arithmetic_path_score(scores: Sequence[float]) -> float:
    _validate(scores)
    return sum(scores) / len(scores)


def maximum_path_score(scores: Sequence[float]) -> float:
    _validate(scores)
    return max(scores)
