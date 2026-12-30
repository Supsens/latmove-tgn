"""Immutable records shared across the research pipeline."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Literal


@dataclass(frozen=True, slots=True)
class AuthEvent:
    event_id: int
    timestamp: int
    source_user: str
    source_host: str
    destination_host: str
    authentication_type: str
    logon_type: str
    success: bool
    label: int = 0

    def __post_init__(self) -> None:
        if self.event_id < 0:
            raise ValueError("event_id must be non-negative")
        if self.timestamp < 0:
            raise ValueError("timestamp must be non-negative")
        if self.label not in (0, 1):
            raise ValueError("label must be 0 or 1")
        if not self.source_host or not self.destination_host:
            raise ValueError("source_host and destination_host must not be empty")


@dataclass(frozen=True, slots=True)
class EventBatch:
    events: tuple[AuthEvent, ...]

    def __post_init__(self) -> None:
        if not self.events:
            raise ValueError("EventBatch requires at least one event")
        timestamp = self.events[0].timestamp
        if any(event.timestamp != timestamp for event in self.events):
            raise ValueError("all events in a batch must have the same timestamp")

    @property
    def timestamp(self) -> int:
        return self.events[0].timestamp

    @property
    def event_ids(self) -> tuple[int, ...]:
        return tuple(event.event_id for event in self.events)


@dataclass(frozen=True, slots=True)
class AlertEdge:
    event_id: str
    timestamp: int
    source: str
    destination: str
    score: float
    threshold: float
    threshold_semantics: Literal["inclusive", "strict"] = "inclusive"

    def __post_init__(self) -> None:
        if not isfinite(self.score):
            raise ValueError("score must be finite")
        if not 0.0 <= self.score <= 1.0:
            raise ValueError("score must be in [0, 1]")
        if not 0.0 <= self.threshold <= 1.0:
            raise ValueError("threshold must be in [0, 1]")
        if self.threshold_semantics not in {"inclusive", "strict"}:
            raise ValueError("threshold_semantics must be inclusive or strict")


@dataclass(frozen=True, slots=True)
class SuspiciousPath:
    path_id: str
    edges: tuple[AlertEdge, ...]
    score: float
    aggregation: str

    def __post_init__(self) -> None:
        if len(self.edges) < 2:
            raise ValueError("a suspicious path requires at least two edges")
        if not isfinite(self.score) or not 0.0 <= self.score <= 1.0:
            raise ValueError("path score must be finite and in [0, 1]")
        for current, following in zip(self.edges, self.edges[1:], strict=False):
            if current.destination != following.source or current.timestamp >= following.timestamp:
                raise ValueError("path edges must be connected and chronological")

    @property
    def event_ids(self) -> tuple[str, ...]:
        return tuple(edge.event_id for edge in self.edges)

    @property
    def nodes(self) -> tuple[str, ...]:
        return (self.edges[0].source, *(edge.destination for edge in self.edges))


@dataclass(frozen=True, slots=True)
class GroundTruthPath:
    path_id: str
    scenario_id: str
    technique: str
    event_ids: tuple[str, ...]
    start_time: int

    def __post_init__(self) -> None:
        if not self.path_id or not self.scenario_id or not self.technique:
            raise ValueError("ground-truth path identifiers must not be empty")
        if not self.event_ids:
            raise ValueError("ground-truth path must contain event IDs")
        if self.start_time < 0:
            raise ValueError("ground-truth start_time must be non-negative")


@dataclass(frozen=True, slots=True)
class DatasetManifest:
    dataset_name: str
    output_dir: Path
    dataset_hash: str
    source_hashes: dict[str, str]
    parquet_hashes: dict[str, str]
    event_count: int
    split_counts: dict[str, int]
    split_benign_counts: dict[str, int]
    split_positive_counts: dict[str, int]
    labelled_event_count: int
    event_id_hashes: dict[str, str]
    feature_columns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AlertThresholdRule:
    """Immutable validation-selected alert decision rule."""

    configured_budget_per_million: int
    validation_event_count: int
    target_alert_count: int
    achieved_alert_count: int
    achieved_validation_alerts_per_million: float
    threshold: float
    threshold_semantics: Literal["inclusive", "strict"]


@dataclass(frozen=True, slots=True)
class RunManifest:
    run_id: str
    run_dir: Path
    model_name: str
    dataset_name: str
    dataset_hash: str
    seed: int
    alert_threshold_rule: AlertThresholdRule

    def __post_init__(self) -> None:
        if not self.run_id or not self.model_name or not self.dataset_hash:
            raise ValueError("run identifiers must not be empty")
        if not 0.0 <= self.alert_threshold_rule.threshold <= 1.0:
            raise ValueError("threshold must be in [0, 1]")
        if self.alert_budget_per_million <= 0:
            raise ValueError("alert_budget_per_million must be positive")

    @property
    def threshold(self) -> float:
        return self.alert_threshold_rule.threshold

    @property
    def alert_budget_per_million(self) -> int:
        return self.alert_threshold_rule.configured_budget_per_million


@dataclass(frozen=True, slots=True)
class AuditReport:
    passed: bool
    errors: tuple[str, ...]
    split_counts: dict[str, int]
    label_counts: dict[str, int]
    redteam_label_rows: dict[str, int]
    redteam_join: dict[str, int | str]
