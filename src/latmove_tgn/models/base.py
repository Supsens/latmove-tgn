"""One score-before-observe interface for every model."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from latmove_tgn.contracts import EventBatch


@dataclass(frozen=True, slots=True)
class ModelBatch:
    events: EventBatch
    features: NDArray[np.float64]

    def __post_init__(self) -> None:
        if self.features.ndim != 2:
            raise ValueError("features must be a two-dimensional matrix")
        if self.features.shape[0] != len(self.events.events):
            raise ValueError("feature row count must equal event count")
        if not np.isfinite(self.features).all():
            raise ValueError("features must be finite")

    @property
    def timestamp(self) -> int:
        return self.events.timestamp


class EventScorer(Protocol):
    model_name: str

    def fit(self, batches: Sequence[ModelBatch]) -> None: ...

    def score_before_observe(
        self,
        batch: ModelBatch,
    ) -> NDArray[np.float64]: ...

    def observe(self, batch: ModelBatch) -> None: ...

    def reset_state(self) -> None: ...

    def save(self, path: Path) -> None: ...


def replay_batches(
    scorer: EventScorer,
    batches: Sequence[ModelBatch],
) -> NDArray[np.float64]:
    """Score each timestamp before allowing the scorer to observe it."""

    outputs: list[NDArray[np.float64]] = []
    for batch in batches:
        scores = np.asarray(scorer.score_before_observe(batch), dtype=np.float64)
        if scores.shape != (len(batch.events.events),):
            raise ValueError(
                f"{scorer.model_name} returned {scores.shape}; "
                f"expected {(len(batch.events.events),)}"
            )
        if not np.isfinite(scores).all():
            raise ValueError(f"{scorer.model_name} scores must be finite")
        if ((scores < 0.0) | (scores > 1.0)).any():
            raise ValueError(f"{scorer.model_name} scores must be in [0, 1]")
        outputs.append(scores)
        scorer.observe(batch)
    if not outputs:
        return np.empty(0, dtype=np.float64)
    return np.concatenate(outputs)
