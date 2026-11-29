"""Train-only feature standardisation shared by every benchmark pipeline."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from latmove_tgn.models.base import ModelBatch

SCALING_VERSION = "train-zscore-v1"


def feature_statistics(
    batches: Sequence[ModelBatch],
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Estimate per-column mean and standard deviation on one partition."""

    if not batches:
        raise ValueError("feature statistics require at least one batch")
    stacked = np.vstack([batch.features for batch in batches])
    mean = stacked.mean(axis=0)
    std = stacked.std(axis=0)
    std = np.where(std < 1e-9, 1.0, std)
    return mean, std


def standardize(
    batches: Sequence[ModelBatch],
    mean: NDArray[np.float64],
    std: NDArray[np.float64],
) -> tuple[ModelBatch, ...]:
    """Rescale features with fixed statistics without re-estimating them."""

    return tuple(
        ModelBatch(batch.events, (batch.features - mean) / std) for batch in batches
    )
