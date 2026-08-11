from dataclasses import replace

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch


def neural_batches(label: int = 0) -> tuple[ModelBatch, ...]:
    pairs = (("C1", "C2"), ("C2", "C3"), ("C3", "C4"), ("C1", "C3"))
    batches = []
    for index, (source, destination) in enumerate(pairs, start=1):
        event = AuthEvent(
            event_id=index,
            timestamp=index,
            source_user="U1",
            source_host=source,
            destination_host=destination,
            authentication_type="NTLM",
            logon_type="Network",
            success=True,
            label=label,
        )
        features = np.array(
            [[index / 10.0, float(source == destination)]],
            dtype=np.float64,
        )
        batches.append(ModelBatch(EventBatch((event,)), features))
    return tuple(batches)


def with_label(batch: ModelBatch, label: int) -> ModelBatch:
    events = tuple(replace(event, label=label) for event in batch.events.events)
    return ModelBatch(EventBatch(events), batch.features.copy())
