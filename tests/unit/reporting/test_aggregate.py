import numpy as np
import pytest

from latmove_tgn.reporting.aggregate import (
    aggregate_values,
    bootstrap_confidence_interval,
)


def test_aggregate_uses_sample_standard_deviation() -> None:
    summary = aggregate_values((0.7, 0.8, 0.9))
    assert summary.count == 3
    assert summary.mean == pytest.approx(0.8)
    assert summary.standard_deviation == pytest.approx(0.1)
    assert summary.minimum == pytest.approx(0.7)
    assert summary.maximum == pytest.approx(0.9)


def test_bootstrap_interval_is_reproducible_and_ordered() -> None:
    first = bootstrap_confidence_interval(np.array([0.7, 0.8, 0.9]), seed=2026)
    second = bootstrap_confidence_interval(np.array([0.7, 0.8, 0.9]), seed=2026)
    assert first == second
    assert first[0] <= 0.8 <= first[1]
