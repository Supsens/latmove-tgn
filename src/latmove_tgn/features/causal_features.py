"""Past-only authentication-event features."""

from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.data.splits import group_atomic_batches

FEATURE_NAMES = (
    "pair_count",
    "source_recency",
    "destination_recency",
    "source_fan_out",
    "destination_fan_in",
    "source_failure_rate",
    "authentication_type_id",
    "logon_type_id",
    "self_loop",
    "current_failure",
    "pair_recency",
)
FEATURE_INDEX = {name: index for index, name in enumerate(FEATURE_NAMES)}


@dataclass(frozen=True, slots=True)
class FeatureVocabulary:
    authentication_types: dict[str, int]
    logon_types: dict[str, int]

    @classmethod
    def fit(cls, events: Iterable[AuthEvent]) -> "FeatureVocabulary":
        authentication_values: set[str] = set()
        logon_values: set[str] = set()
        for event in events:
            authentication_values.add(event.authentication_type)
            logon_values.add(event.logon_type)
        authentication_types = {
            value: index
            for index, value in enumerate(sorted(authentication_values), start=1)
        }
        logon_types = {
            value: index
            for index, value in enumerate(sorted(logon_values), start=1)
        }
        return cls(authentication_types, logon_types)


class CausalFeatureState:
    """Mutable history that is read by transform and changed only by observe."""

    def __init__(
        self,
        vocabulary: FeatureVocabulary,
        window_seconds: int = 3_600,
    ) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.vocabulary = vocabulary
        self.window_seconds = window_seconds
        self.pair_counts: Counter[tuple[str, str]] = Counter()
        self.pair_last_seen: dict[tuple[str, str], int] = {}
        self.source_last_seen: dict[str, int] = {}
        self.destination_last_seen: dict[str, int] = {}
        self.source_recent: dict[str, deque[tuple[int, str]]] = defaultdict(deque)
        self.destination_recent: dict[str, deque[tuple[int, str]]] = defaultdict(deque)
        self.source_total: Counter[str] = Counter()
        self.source_failures: Counter[str] = Counter()
        self.last_timestamp: int | None = None
        self.total_events = 0

    def snapshot(self) -> tuple[object, ...]:
        """Return a stable state summary used for purity verification."""

        return (
            tuple(sorted(self.pair_counts.items())),
            tuple(sorted(self.pair_last_seen.items())),
            tuple(sorted(self.source_last_seen.items())),
            tuple(sorted(self.destination_last_seen.items())),
            tuple(sorted(self.source_total.items())),
            tuple(sorted(self.source_failures.items())),
            self.last_timestamp,
            self.total_events,
        )

    @staticmethod
    def _recency(last_seen: int | None, timestamp: int) -> float:
        return -1.0 if last_seen is None else float(timestamp - last_seen)

    def _unique_recent(
        self,
        history: Sequence[tuple[int, str]],
        timestamp: int,
    ) -> float:
        cutoff = timestamp - self.window_seconds
        return float(len({peer for seen_at, peer in history if seen_at >= cutoff}))

    def transform(self, batch: EventBatch) -> NDArray[np.float64]:
        """Calculate current-event features without mutating history."""

        if self.last_timestamp is not None and batch.timestamp < self.last_timestamp:
            raise ValueError("feature batches are out of order")
        rows: list[list[float]] = []
        for event in batch.events:
            pair = (event.source_host, event.destination_host)
            total = self.source_total[event.source_host]
            failures = self.source_failures[event.source_host]
            rows.append(
                [
                    float(self.pair_counts[pair]),
                    self._recency(
                        self.source_last_seen.get(event.source_host),
                        event.timestamp,
                    ),
                    self._recency(
                        self.destination_last_seen.get(event.destination_host),
                        event.timestamp,
                    ),
                    self._unique_recent(
                        self.source_recent.get(event.source_host, ()),
                        event.timestamp,
                    ),
                    self._unique_recent(
                        self.destination_recent.get(event.destination_host, ()),
                        event.timestamp,
                    ),
                    float(failures / total) if total else 0.0,
                    float(
                        self.vocabulary.authentication_types.get(
                            event.authentication_type,
                            0,
                        )
                    ),
                    float(self.vocabulary.logon_types.get(event.logon_type, 0)),
                    float(event.source_host == event.destination_host),
                    float(not event.success),
                    self._recency(self.pair_last_seen.get(pair), event.timestamp),
                ]
            )
        return np.asarray(rows, dtype=np.float64)

    def observe(self, batch: EventBatch) -> None:
        """Update history after an entire equal-timestamp batch is scored."""

        if self.last_timestamp is not None and batch.timestamp < self.last_timestamp:
            raise ValueError("feature batches are out of order")
        cutoff = batch.timestamp - self.window_seconds
        for event in batch.events:
            source_history = self.source_recent[event.source_host]
            while source_history and source_history[0][0] < cutoff:
                source_history.popleft()
            destination_history = self.destination_recent[event.destination_host]
            while destination_history and destination_history[0][0] < cutoff:
                destination_history.popleft()

            pair = (event.source_host, event.destination_host)
            self.pair_counts[pair] += 1
            self.pair_last_seen[pair] = event.timestamp
            self.source_last_seen[event.source_host] = event.timestamp
            self.destination_last_seen[event.destination_host] = event.timestamp
            source_history.append((event.timestamp, event.destination_host))
            destination_history.append((event.timestamp, event.source_host))
            self.source_total[event.source_host] += 1
            self.source_failures[event.source_host] += int(not event.success)
            self.total_events += 1
        self.last_timestamp = batch.timestamp


def calculate_features(
    events: Iterable[AuthEvent],
    vocabulary: FeatureVocabulary,
) -> NDArray[np.float64]:
    """Calculate causal features for a chronological event sequence."""

    state = CausalFeatureState(vocabulary)
    chunks: list[NDArray[np.float64]] = []
    for batch in group_atomic_batches(events):
        chunks.append(state.transform(batch))
        state.observe(batch)
    if not chunks:
        return np.empty((0, len(FEATURE_NAMES)), dtype=np.float64)
    return np.concatenate(chunks, axis=0)
