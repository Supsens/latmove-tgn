"""Observable, non-attention explanation reasons."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExplanationReason:
    code: str
    evidence: str


def explain_edge(features: dict[str, float]) -> tuple[ExplanationReason, ...]:
    """Map supplied causal feature values to transparent reason codes."""

    reasons = []
    if features.get("pair_count") == 0.0:
        reasons.append(ExplanationReason("new_host_pair", "prior pair count = 0"))
    if features.get("source_fan_out", 0.0) >= 5.0:
        reasons.append(
            ExplanationReason(
                "elevated_fan_out",
                f"recent unique destinations = {features['source_fan_out']:.0f}",
            )
        )
    pair_recency = features.get("pair_recency", -1.0)
    if 0.0 <= pair_recency <= 30.0:
        reasons.append(
            ExplanationReason(
                "rapid_repeat",
                f"pair repeated after {pair_recency:.0f} seconds",
            )
        )
    if features.get("source_failure_rate", 0.0) >= 0.25:
        reasons.append(
            ExplanationReason(
                "elevated_failure_rate",
                f"prior failure rate = {features['source_failure_rate']:.2f}",
            )
        )
    return tuple(reasons)
