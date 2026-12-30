"""Supervised XGBoost scenario baseline."""

from pathlib import Path

import numpy as np
import pytest

from latmove_tgn.config import load_config
from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.evaluation.evaluator import execute_protocol
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.feature_models import XGBoostScenarioScorer
from latmove_tgn.models.registry import create_model


def make_batch(
    features: np.ndarray,
    labels: np.ndarray | None = None,
    timestamp: int = 1,
) -> ModelBatch:
    if labels is None:
        labels = np.zeros(features.shape[0], dtype=np.int64)
    events = tuple(
        AuthEvent(
            index,
            timestamp,
            "U1",
            f"C{index}",
            f"C{index + 1}",
            "NTLM",
            "Network",
            True,
            int(labels[index]),
        )
        for index in range(features.shape[0])
    )
    return ModelBatch(EventBatch(events), features)


def separable_batches() -> tuple[ModelBatch, ModelBatch]:
    benign = np.array([[0.0, 0.0], [0.2, -0.1], [0.1, 0.3], [-0.2, 0.0]])
    malicious = np.array([[4.0, 4.0], [4.5, 3.8], [3.7, 4.2], [4.1, 4.6]])
    train = make_batch(
        np.vstack((benign, malicious)),
        np.array([0, 0, 0, 0, 1, 1, 1, 1], dtype=np.int64),
    )
    evaluation = make_batch(
        np.array([[0.0, 0.1], [4.2, 4.1]]),
        np.array([0, 1], dtype=np.int64),
    )
    return train, evaluation


def test_xgboost_learns_separable_training_labels() -> None:
    train, evaluation = separable_batches()
    scorer = XGBoostScenarioScorer(seed=42, n_estimators=32)
    scorer.fit((train,))
    scores = scorer.score_before_observe(evaluation)
    assert scores.shape == (2,)
    assert np.isfinite(scores).all()
    assert ((scores >= 0.0) & (scores <= 1.0)).all()
    assert scores[1] > scores[0]


def test_xgboost_requires_both_training_classes() -> None:
    benign = make_batch(np.zeros((4, 2)))
    scorer = XGBoostScenarioScorer(seed=42, n_estimators=8)
    with pytest.raises(ValueError, match="benign and malicious"):
        scorer.fit((benign,))


def test_xgboost_scores_ignore_event_labels_and_reload(tmp_path: Path) -> None:
    train, evaluation = separable_batches()
    scorer = XGBoostScenarioScorer(seed=42, n_estimators=16)
    scorer.fit((train,))
    zero_labels = scorer.score_before_observe(
        make_batch(evaluation.features, np.zeros(2, dtype=np.int64))
    )
    one_labels = scorer.score_before_observe(
        make_batch(evaluation.features, np.ones(2, dtype=np.int64))
    )
    np.testing.assert_allclose(zero_labels, one_labels)
    checkpoint = tmp_path / "xgboost.bin"
    scorer.save(checkpoint)
    loaded = XGBoostScenarioScorer.load(checkpoint)
    np.testing.assert_allclose(
        zero_labels,
        loaded.score_before_observe(make_batch(evaluation.features)),
    )


def test_registry_builds_xgboost_with_configured_hyperparams() -> None:
    config = load_config(Path("configs/dev.yaml"))
    scorer = create_model(
        "xgboost_scenario",
        42,
        config,
        Path("configs/models"),
        Path("configs/ablations"),
    )
    assert isinstance(scorer, XGBoostScenarioScorer)
    assert scorer.n_estimators == 200
    assert scorer.max_depth == 4
    assert scorer.learning_rate == 0.1


def test_execute_protocol_passes_training_labels_to_supervised_scorer(
    tmp_path: Path,
) -> None:
    train, _ = separable_batches()
    validation = make_batch(
        np.array([[0.1, 0.2], [4.0, 4.3]]),
        np.array([0, 1], dtype=np.int64),
        timestamp=2,
    )
    test = make_batch(
        np.array([[0.0, 0.0], [4.1, 4.2]]),
        np.array([0, 1], dtype=np.int64),
        timestamp=3,
    )
    scorer = XGBoostScenarioScorer(seed=42, n_estimators=16)
    protocol = execute_protocol(
        scorer,
        (train,),
        (validation,),
        (test,),
        10_000,
        tmp_path / "checkpoint" / "xgboost.bin",
    )
    assert protocol.test_scores.shape == (2,)
    assert np.isfinite(protocol.test_scores).all()
    assert protocol.test_scores[1] > protocol.test_scores[0]
