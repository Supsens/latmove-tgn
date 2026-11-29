"""Chronological split and equal-timestamp batching helpers."""

from collections.abc import Iterable, Iterator
from typing import Literal

from latmove_tgn.config import SplitConfig
from latmove_tgn.contracts import AuthEvent, EventBatch

SplitName = Literal["train", "validation", "test"]


def assign_split(timestamp: int, config: SplitConfig) -> SplitName:
    """Assign a timestamp to a half-open chronological split."""

    if timestamp < config.train_end:
        return "train"
    if timestamp < config.validation_end:
        return "validation"
    return "test"


def group_atomic_batches(events: Iterable[AuthEvent]) -> Iterator[EventBatch]:
    """Group a chronological stream without separating equal timestamps."""

    pending: list[AuthEvent] = []
    pending_timestamp: int | None = None
    for event in events:
        if pending_timestamp is not None and event.timestamp < pending_timestamp:
            raise ValueError(
                f"authentication events are out of order: "
                f"{event.timestamp} follows {pending_timestamp}"
            )
        if pending_timestamp is not None and event.timestamp != pending_timestamp:
            yield EventBatch(tuple(pending))
            pending = []
        pending.append(event)
        pending_timestamp = event.timestamp
    if pending:
        yield EventBatch(tuple(pending))
