"""Authentication features for real and counterfactual destinations."""

from collections.abc import Sequence
from dataclasses import replace

import numpy as np
from numpy.typing import NDArray

from latmove_tgn.contracts import EventBatch
from latmove_tgn.features.causal_features import CausalFeatureState, FeatureVocabulary


class AuthTrainingHistory:
    """Score destinations from the same past, then observe the actual batch."""

    def __init__(self, vocabulary: FeatureVocabulary) -> None:
        self.state = CausalFeatureState(vocabulary)

    def features(
        self, batch: EventBatch, destinations: Sequence[str]
    ) -> NDArray[np.float64]:
        if self.state.last_timestamp is not None and batch.timestamp <= self.state.last_timestamp:
            raise ValueError("feature history must end strictly before the scored timestamp")
        events = tuple(
            replace(event, destination_host=destination)
            for event, destination in zip(batch.events, destinations, strict=True)
        )
        return self.state.transform(EventBatch(events))

    def observe(self, batch: EventBatch) -> None:
        if self.state.last_timestamp is not None and batch.timestamp <= self.state.last_timestamp:
            raise ValueError("timestamp batches must be observed once in chronological order")
        self.state.observe(batch)
