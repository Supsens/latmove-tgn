from pathlib import Path

import pytest

from latmove_tgn.contracts import (
    AlertEdge,
    AlertThresholdRule,
    AuthEvent,
    EventBatch,
    RunManifest,
    SuspiciousPath,
)


def event(event_id: int, timestamp: int, label: int = 0) -> AuthEvent:
    return AuthEvent(
        event_id=event_id,
        timestamp=timestamp,
        source_user="U1@DOM1",
        source_host="C1",
        destination_host="C2",
        authentication_type="NTLM",
        logon_type="Network",
        success=True,
        label=label,
    )


def test_event_rejects_invalid_label() -> None:
    with pytest.raises(ValueError, match="label"):
        event(1, 10, label=2)


def test_event_batch_requires_one_atomic_timestamp() -> None:
    with pytest.raises(ValueError, match="same timestamp"):
        EventBatch(events=(event(1, 20), event(2, 21)))


def test_event_batch_requires_events() -> None:
    with pytest.raises(ValueError, match="at least one"):
        EventBatch(events=())


def test_batch_exposes_ids_and_timestamp() -> None:
    batch = EventBatch(events=(event(2, 20), event(3, 20)))
    assert batch.timestamp == 20
    assert batch.event_ids == (2, 3)


def test_run_manifest_rejects_invalid_threshold(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="threshold"):
        RunManifest(
            run_id="run",
            run_dir=tmp_path,
            model_name="tgn",
            dataset_name="fixture",
            dataset_hash="abc",
            seed=42,
            alert_threshold_rule=AlertThresholdRule(
                configured_budget_per_million=100,
                validation_event_count=1,
                target_alert_count=0,
                achieved_alert_count=0,
                achieved_validation_alerts_per_million=0.0,
                threshold=1.1,
                threshold_semantics="strict",
            ),
        )


def test_alert_edge_rejects_non_finite_score() -> None:
    with pytest.raises(ValueError, match="finite"):
        AlertEdge("e1", 10, "C1", "C2", float("nan"), 0.8)


def test_suspicious_path_requires_connected_ordered_hops() -> None:
    edges = (
        AlertEdge("e1", 10, "C1", "C2", 0.8, 0.7),
        AlertEdge("e2", 9, "C9", "C3", 0.9, 0.7),
    )
    with pytest.raises(ValueError, match="connected and chronological"):
        SuspiciousPath(
            path_id="p1",
            edges=edges,
            score=0.85,
            aggregation="geometric_mean",
        )
