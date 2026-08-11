"""Traditional feature-only anomaly baselines."""

import pickle
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import IsolationForest

from latmove_tgn.models.base import ModelBatch


class IsolationForestScorer:
    """Isolation Forest with validation-only empirical score calibration."""

    model_name = "isolation_forest"

    def __init__(self, seed: int, trees: int = 200) -> None:
        if trees <= 0:
            raise ValueError("trees must be positive")
        self.seed = seed
        self.trees = trees
        self.estimator = IsolationForest(
            n_estimators=trees,
            random_state=seed,
            contamination="auto",
            n_jobs=-1,
        )
        self.calibration: NDArray[np.float64] | None = None
        self.fitted = False

    @staticmethod
    def _matrix(batches: Sequence[ModelBatch]) -> NDArray[np.float64]:
        if not batches:
            raise ValueError("at least one model batch is required")
        return np.concatenate([batch.features for batch in batches], axis=0)

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        self.estimator.fit(self._matrix(batches))
        self.fitted = True

    def _raw_anomaly(self, features: NDArray[np.float64]) -> NDArray[np.float64]:
        if not self.fitted:
            raise RuntimeError("IsolationForestScorer must be fitted before scoring")
        return np.asarray(-self.estimator.decision_function(features), dtype=np.float64)

    def calibrate(self, batches: Sequence[ModelBatch]) -> None:
        """Fit an empirical CDF from validation features without labels."""

        self.calibration = np.sort(self._raw_anomaly(self._matrix(batches)))

    def score_before_observe(
        self,
        batch: ModelBatch,
    ) -> NDArray[np.float64]:
        if self.calibration is None or self.calibration.size == 0:
            raise RuntimeError("IsolationForestScorer must be calibrated before scoring")
        raw = self._raw_anomaly(batch.features)
        ranks = np.searchsorted(self.calibration, raw, side="right")
        return np.asarray(ranks / self.calibration.size, dtype=np.float64)

    def observe(self, batch: ModelBatch) -> None:
        del batch

    def reset_state(self) -> None:
        """Static feature models have no online state."""

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as handle:
            pickle.dump(self, handle, protocol=pickle.HIGHEST_PROTOCOL)

    @classmethod
    def load(cls, path: Path) -> "IsolationForestScorer":
        with path.open("rb") as handle:
            loaded = pickle.load(handle)
        if not isinstance(loaded, cls):
            raise ValueError("checkpoint is not an IsolationForestScorer")
        return loaded
