from pathlib import Path

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.feature_models import IsolationForestScorer


def make_batch(features: np.ndarray, label: int = 0) -> ModelBatch:
    events = tuple(
        AuthEvent(
            index,
            1,
            "U1",
            f"C{index}",
            f"C{index + 1}",
            "NTLM",
            "Network",
            True,
            label,
        )
        for index in range(features.shape[0])
    )
    return ModelBatch(EventBatch(events), features)


def test_isolation_forest_uses_training_and_validation_features() -> None:
    axis = np.linspace(-0.2, 0.2, 10)
    x_grid, y_grid = np.meshgrid(axis, axis)
    train = make_batch(np.column_stack((x_grid.ravel(), y_grid.ravel())))
    validation = make_batch(np.array([[0.05, 0.05], [3.0, 3.0]]))
    scorer = IsolationForestScorer(seed=42, trees=32)
    scorer.fit((train,))
    scorer.calibrate((validation,))
    scores = scorer.score_before_observe(validation)
    assert scores.shape == (2,)
    assert np.isfinite(scores).all()
    assert ((scores >= 0.0) & (scores <= 1.0)).all()
    assert scores[1] > scores[0]


def test_isolation_forest_ignores_labels_and_reloads(tmp_path: Path) -> None:
    features = np.array([[0.0, 0.0], [0.1, 0.1], [2.0, 2.0], [3.0, 3.0]])
    scorer = IsolationForestScorer(seed=42, trees=16)
    scorer.fit((make_batch(features),))
    scorer.calibrate((make_batch(features),))
    zero_labels = scorer.score_before_observe(make_batch(features, label=0))
    one_labels = scorer.score_before_observe(make_batch(features, label=1))
    np.testing.assert_allclose(zero_labels, one_labels)
    checkpoint = tmp_path / "isolation.joblib"
    scorer.save(checkpoint)
    loaded = IsolationForestScorer.load(checkpoint)
    np.testing.assert_allclose(
        zero_labels,
        loaded.score_before_observe(make_batch(features)),
    )
