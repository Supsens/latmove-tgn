"""Versioned live contracts. Labels and client-provided scores are not inputs."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LiveEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    schema_version: Literal["auth-event-v1"] = "auth-event-v1"
    environment_id: str = Field(min_length=1, max_length=128)
    producer_id: str = Field(min_length=1, max_length=128)
    external_event_id: str = Field(min_length=1, max_length=256)
    event_time_us: int = Field(ge=0, le=253402300799999999)
    timestamp_resolution_us: int = Field(ge=1, le=60_000_000)
    clock_provenance: str = Field(min_length=1, max_length=256)
    source_host: str = Field(min_length=1, max_length=256)
    destination_host: str = Field(min_length=1, max_length=256)
    user: str | None = Field(default=None, max_length=256)
    authentication_type: str | None = Field(default=None, max_length=128)
    logon_type: str | None = Field(default=None, max_length=128)
    outcome: Literal["success", "failure", "unknown"]
    connector_version: str = Field(min_length=1, max_length=128)
    original_event_ref: str = Field(min_length=1, max_length=1024)
    original_record: str | None = Field(default=None, max_length=8192)

    @field_validator("source_host", "destination_host")
    @classmethod
    def resolved_identity(cls, value: str) -> str:
        if value.lower() in {"-", "unknown", "n/a", "0.0.0.0", "::"}:
            raise ValueError("source and destination identities must be resolved")
        return value


class LiveDecision(BaseModel):
    schema_version: Literal["auth-decision-v1"] = "auth-decision-v1"
    event_id: int
    environment_id: str
    processing_sequence: int
    state_epoch: str
    model_name: str
    bundle_hash: str
    event_time_us: int
    received_time_us: int
    source_host: str
    destination_host: str
    anomaly_score: float
    threshold: float
    threshold_semantics: Literal["inclusive", "strict"]
    is_alert: bool
    calibration_status: Literal["uncalibrated"] = "uncalibrated"
    calibrated_probability: None = None
    warm_up: bool
    missing_fields: list[str]
    unknown_categories: list[str]
    evidence_event_ids: list[int]
    scoring_latency_ms: float
    receive_to_decision_ms: float
    original_event_ref: str
    original_record: str | None
