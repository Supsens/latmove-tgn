"""Train-only feature standardisation behaviour."""

from __future__ import annotations

import numpy as np
import pytest

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.features.scaling import (
    SCALING_VERSION,
    feature_statistics,
    standardize,
)
from latmove_tgn.models.base import ModelBatch


def _batch(rows: list[list[float]], timestamp: int = 10) -> ModelBatch:
    features = np.asarray(rows, dtype=np.float64)
    events = tuple(
        AuthEvent(
            event_id=index,
            timestamp=timestamp,
            source_user="u",
            source_host=f"s{index}",
            destination_host=f"d{index}",
            authentication_type="type",
            logon_type="logon",
            success=True,
            label=0,
        )
        for index in range(features.shape[0])
    )
    return ModelBatch(EventBatch(events), features)


def test_statistics_are_estimated_on_one_partition_only() -> None:
    train = [_batch([[0.0, 10.0], [2.0, 20.0]], timestamp=1)]
    held_out = [_batch([[1000.0, 5000.0]], timestamp=2)]
    mean, std = feature_statistics(train)
    assert mean == pytest.approx([1.0, 15.0])
    assert std == pytest.approx([1.0, 5.0])
    standardized = standardize(held_out, mean, std)[0]
    assert standardized.features[0, 0] == pytest.approx(999.0)
    assert standardized.features[0, 1] == pytest.approx(997.0)


def test_constant_columns_use_unit_scale() -> None:
    batches = [_batch([[5.0, 1.0], [5.0, 3.0]])]
    _, std = feature_statistics(batches)
    assert std[0] == 1.0
    assert std[1] == pytest.approx(1.0)


def test_standardized_training_partition_is_centered() -> None:
    batches = [_batch([[0.0, 100.0], [10.0, 0.0], [20.0, 50.0]])]
    mean, std = feature_statistics(batches)
    scaled = standardize(batches, mean, std)
    stacked = np.vstack([batch.features for batch in scaled])
    assert stacked.mean(axis=0) == pytest.approx([0.0, 0.0], abs=1e-12)
    assert stacked.std(axis=0) == pytest.approx([1.0, 1.0], abs=1e-12)


def test_standardize_does_not_mutate_inputs() -> None:
    batches = [_batch([[0.0, 8.0], [4.0, 0.0]])]
    original = batches[0].features.copy()
    mean, std = feature_statistics(batches)
    standardize(batches, mean, std)
    assert batches[0].features == pytest.approx(original)


def test_scaling_version_is_stable() -> None:
    assert SCALING_VERSION == "train-zscore-v1"
