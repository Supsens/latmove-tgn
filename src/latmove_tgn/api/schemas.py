"""Validated public response contracts for the dashboard API."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RunInfo(ApiModel):
    run_id: str
    dataset_name: str
    dataset_hash: str
    model_name: str
    seed: int
    alert_budget_per_million: int
    configured_alert_budget_per_million: int
    validation_event_count: int
    target_validation_alert_count: int
    achieved_validation_alert_count: int
    achieved_validation_alerts_per_million: float
    threshold_semantics: Literal["inclusive", "strict"]
    event_count: int
    alert_count: int
    path_count: int


class RunSummary(RunInfo):
    threshold: float = Field(ge=0.0, le=1.0)
    event_metrics: dict[str, object]
    path_metrics: dict[str, object]
    timing: dict[str, object]
    memory: dict[str, object]


class EventRecord(ApiModel):
    event_id: str
    timestamp_seconds: int
    source: str
    destination: str
    label: int = Field(ge=0, le=1)
    anomaly_score: float = Field(ge=0.0, le=1.0)
    configured_alert_budget_per_million: int
    validation_event_count: int
    target_validation_alert_count: int
    achieved_validation_alert_count: int
    achieved_validation_alerts_per_million: float
    threshold: float = Field(ge=0.0, le=1.0)
    threshold_semantics: Literal["inclusive", "strict"]
    is_alert: bool
    graph_score: float | None = Field(default=None,ge=0.0,le=1.0)
    sequence_score: float | None = Field(default=None,ge=0.0,le=1.0)
    gate: float | None = Field(default=None,ge=0.0,le=1.0)
    source_risk: float | None = Field(default=None,ge=0.0,le=1.0)
    destination_risk: float | None = Field(default=None,ge=0.0,le=1.0)
    risk_evidence: float | None = Field(default=None,ge=0.0,le=1.0)
    flow_coverage: float | None = Field(default=None,ge=0.0,le=1.0)


class PathEdgeRecord(ApiModel):
    event_id: str
    timestamp_seconds: int
    source: str
    destination: str
    anomaly_score: float = Field(ge=0.0, le=1.0)
    threshold: float = Field(ge=0.0, le=1.0)
    threshold_semantics: Literal["inclusive", "strict"]


class ScenarioRunInfo(ApiModel):
    run_id: str
    dataset: str
    scenario_digest: str
    model_name: str
    seed: int
    held_out_technique: str
    alert_budget_per_million: int
    has_risk_trail: bool
    test_event_count: int
    test_path_count: int
    alert_count: int
    path_count: int


class RiskTrailEvent(ApiModel):
    event_id: str
    timestamp: int
    source: str
    destination: str
    score: float = Field(ge=0.0, le=1.0)
    source_risk: float = Field(ge=0.0, le=1.0)
    destination_risk: float = Field(ge=0.0, le=1.0)
    novelty: float = Field(ge=0.0, le=1.0)


class HostRisk(ApiModel):
    risk: float = Field(ge=0.0, le=1.0)
    updated_at: int | None


class RiskTrail(ApiModel):
    supported: bool
    events: tuple[RiskTrailEvent, ...]
    hosts: dict[str, HostRisk]


class PathRecord(ApiModel):
    path_id: str
    event_ids: tuple[str, ...]
    nodes: tuple[str, ...]
    score: float = Field(ge=0.0, le=1.0)
    aggregation: str
    edges: tuple[PathEdgeRecord, ...]

    @model_validator(mode="after")
    def validate_edge_chain(self) -> Self:
        for current, following in zip(self.edges, self.edges[1:], strict=False):
            if current.destination != following.source:
                raise ValueError("path edges must be directionally connected")
            if current.timestamp_seconds >= following.timestamp_seconds:
                raise ValueError("path edge timestamps must be strictly increasing")
        return self
