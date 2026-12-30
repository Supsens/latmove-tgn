"""Efficient paired AP bootstrap, preserving score ties and temporal blocks."""

import numpy as np
from sklearn.metrics import average_precision_score


def paired_ap_intervals(labels, score_a, score_b, timestamps, *, block_seconds=86400,
                        repetitions=2000, seed=20261106, family_size=3):
    """Return marginal and Bonferroni family-wise percentile intervals.

    Each replicate draws shared temporal blocks, then shared training seeds.
    AP is evaluated only at score groups containing positives: all negatives
    still contribute to the weighted precision denominators. This is exactly
    weighted AP, not an approximation that subsamples the negative population.
    """
    labels = np.asarray(labels)
    a, b = np.atleast_2d(score_a), np.atleast_2d(score_b)
    timestamps = np.asarray(timestamps)
    if (labels.ndim != 1 or not labels.size or timestamps.shape != labels.shape
            or a.shape != b.shape or a.shape[1] != labels.size or not a.shape[0]):
        raise ValueError("paired scores require matching non-empty seeds and events")
    if (not np.isin(labels, (0, 1)).all() or not labels.any()
            or not np.isfinite(timestamps).all() or not np.isfinite(a).all()
            or not np.isfinite(b).all()):
        raise ValueError("binary labels with positives and finite scores/times required")
    if block_seconds <= 0 or repetitions < 1 or family_size < 1:
        raise ValueError("positive block length, repetitions and family size required")
    blocks, block_ids = np.unique(timestamps // block_seconds, return_inverse=True)
    if len(blocks) < 2:
        raise ValueError("at least two temporal blocks required")

    def prepare(values):
        order = np.argsort(-values, kind="stable")
        ordered_labels = labels[order]
        ends = np.r_[np.flatnonzero(np.diff(values[order]) != 0), labels.size - 1]
        positive_cumulative = np.cumsum(ordered_labels)[ends]
        ends = ends[np.diff(np.r_[0, positive_cumulative]) > 0]
        totals, positives = [], []
        for block in range(len(blocks)):
            mask = block_ids[order] == block
            totals.append(np.cumsum(mask)[ends])
            positives.append(np.cumsum(mask * ordered_labels)[ends])
        total = np.asarray(totals).T
        positive = np.asarray(positives).T
        delta = np.diff(positive, axis=0, prepend=np.zeros((1, len(blocks))))
        return total, positive, delta

    # Match the existing historical bootstrap's draw order, retaining its seed.
    rng = np.random.default_rng(seed)
    block_draws, seed_draws = [], []
    dropped = 0
    positive_blocks = np.bincount(block_ids, weights=labels, minlength=len(blocks))
    for _ in range(repetitions):
        counts = np.bincount(rng.integers(0, len(blocks), len(blocks)), minlength=len(blocks))
        if not np.dot(counts, positive_blocks):
            dropped += 1
            continue
        block_draws.append(counts)
        seed_draws.append(np.bincount(rng.integers(0, len(a), len(a)), minlength=len(a)))
    if not block_draws:
        raise ValueError("no bootstrap replicate contained positives")
    weights = np.asarray(block_draws)

    def resampled_ap(values):
        total, positive, delta = prepare(values)
        denominator = weights @ total.T
        numerator = weights @ positive.T
        precision = np.divide(numerator, denominator, out=np.zeros_like(numerator, dtype=float),
                              where=denominator > 0)
        return (precision * (weights @ delta.T)).sum(axis=1) / numerator[:, -1]

    differences = np.column_stack([resampled_ap(x) - resampled_ap(y)
                                   for x, y in zip(a, b, strict=True)])
    samples = (differences * np.asarray(seed_draws)).sum(axis=1) / len(a)
    tail = .05 / (2 * family_size)
    return {
        "mean_ap_difference": float(np.mean([
            average_precision_score(labels, x) - average_precision_score(labels, y)
            for x, y in zip(a, b, strict=True)])),
        "ci95": np.quantile(samples, [.025, .975]).tolist(),
        "familywise_ci95": np.quantile(samples, [tail, 1 - tail]).tolist(),
        "family_size": family_size, "replicates": len(samples),
        "requested_replicates": repetitions, "no_positive_replicates": dropped,
        "block_seconds": block_seconds, "temporal_block_count": len(blocks),
        "seed_count": len(a), "bootstrap_seed": seed,
        "method": "paired temporal-block and training-seed percentile bootstrap",
        "multiplicity": "Bonferroni-adjusted percentile bounds; approximate bootstrap coverage",
    }
