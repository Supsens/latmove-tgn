from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "demo/ops-data/seed.json"
ARCHIVE_IDS = {
    "12428700", "12478350", "12820800", "13168740", "13232430", "13438830", "14662080",
}
MODEL = ROOT / "artifacts/windows-trained-prototype/bundle"
ORIGIN = {"Origin": "http://127.0.0.1"}
ENDPOINT = "/api/ops/ingest"
BATCH = ENDPOINT + "/batch"


def _intake(db, bundle=MODEL, *, workspace=False):
    from scripts.ops_ingest import create_ingest_router
    from scripts.ops_store import create_ops_router

    app = FastAPI()
    if workspace:
        app.include_router(create_ops_router(db, SEED))
    app.include_router(create_ingest_router(db, bundle))
    return app


def _local(app):
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345))


def _event(event_id, **updates):
    return {"event_id": event_id, "source": "workstation-local", "destination": "file-local",
            "account": "ops-test", "protocol": "Kerberos", "outcome": "failure", **updates}


def test_intake_rejects_nonlocal_cross_origin_or_malformed_requests(tmp_path):
    app = _intake(tmp_path / "ops.sqlite3", tmp_path / "missing-bundle")
    with _local(app) as client:
        assert client.post(ENDPOINT, json=_event("one")).status_code == 403
        assert client.post(ENDPOINT, json=_event("one"),
                           headers={"Origin": "https://example.test"}).status_code == 403
        assert client.post(ENDPOINT, json=_event("one", score=1), headers=ORIGIN).status_code == 422
        assert client.post(ENDPOINT, content=b"{}", headers=ORIGIN).status_code == 415
        assert client.post(ENDPOINT, content=b" " * 16385, headers={
            **ORIGIN, "Content-Type": "application/json",
        }).status_code == 413
    assert not list(tmp_path.iterdir()), "rejected requests must not create an intake journal"


def test_batch_validation_rejects_an_incomplete_timestamp_group_before_writes(tmp_path):
    with _local(_intake(tmp_path / "ops.sqlite3", tmp_path / "missing-bundle")) as client:
        no_origin = client.post(BATCH, json={"events": [_event("one", timestamp=100)]})
        assert no_origin.status_code == 403
        invalid_groups = [
            [], [_event("no-time")],
            [_event("one", timestamp=100), _event("two", timestamp=101)],
            [_event("one", timestamp=100), _event("one", timestamp=100)],
            [_event(f"row-{i}", timestamp=100) for i in range(513)],
        ]
        for group in invalid_groups:
            bad = client.post(BATCH, json={"events": group}, headers=ORIGIN)
            assert bad.status_code == 422
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(not (MODEL / "model.pt").is_file(), reason="trained inference bundle absent")
def test_batch_scores_one_same_second_group_and_handles_retries_and_watermark(tmp_path):
    db = tmp_path / "ops.sqlite3"
    group = [_event(i, timestamp=100, outcome="success") for i in ("bbb", "aaa")]
    with _local(_intake(db, workspace=True)) as client:
        response = client.post(BATCH, json={"events": group}, headers=ORIGIN)
        assert response.status_code == 200
        receipts = response.json()["results"]
        assert [r["event_id"] for r in receipts] == ["local:bbb", "local:aaa"]
        assert all(r["status"] == "scored" and r["detector"]["warm_up"] for r in receipts)
        assert receipts[0]["detector"]["score"] == receipts[1]["detector"]["score"]

    with _local(_intake(db, workspace=True)) as client:
        retry = client.post(BATCH, json={"events": group}, headers=ORIGIN).json()["results"]
        assert retry == [{**r, "duplicate": True} for r in receipts]
        for timestamp in (99, 100):
            late_event = _event(f"late{timestamp}", timestamp=timestamp)
            late = client.post(BATCH, json={"events": [late_event]}, headers=ORIGIN)
            audit = late.json()["results"][0]
            assert audit["status"] == "quarantined"
            assert audit["visible_in_workspace"] is False
        fresh = _event("next", timestamp=101, outcome="success")
        conflict = client.post(BATCH, json={"events": [fresh, {**group[0], "timestamp": 101}]},
                               headers=ORIGIN)
        assert conflict.status_code == 409
        later = client.post(BATCH, json={"events": [fresh]}, headers=ORIGIN).json()["results"]
        assert later[0]["status"] == "scored" and later[0]["duplicate"] is False
        host = client.get("/api/ops/hosts/workstation-local").json()
        assert {e["id"] for e in host["events"]} == {"local:aaa", "local:bbb", "local:next"}


@pytest.mark.skipif(not (MODEL / "model.pt").is_file(), reason="trained inference bundle absent")
def test_batch_rule_uses_strictly_earlier_history_and_one_canonical_tie(tmp_path):
    with _local(_intake(tmp_path / "ops.sqlite3", workspace=True)) as client:
        first = [_event(i, timestamp=100) for i in ("one", "two")]
        initial = client.post(BATCH, json={"events": first}, headers=ORIGIN).json()["results"]
        assert all(r["status"] == "scored" and not r["alert_ids"] for r in initial)
        group = [_event(i, timestamp=101) for i in ("last", "first")]
        receipts = client.post(BATCH, json={"events": group}, headers=ORIGIN).json()["results"]
        assert [r["alert_ids"] for r in receipts] == [[], ["local:first:failures"]]
        detail = client.get("/api/ops/alerts/local:first:failures").json()
        assert {e["id"] for e in detail["events"]} == {"local:one", "local:two", "local:first"}


@pytest.mark.skipif(not (MODEL / "model.pt").is_file(), reason="trained inference bundle absent")
@pytest.mark.parametrize(("earlier", "group_ids", "evidence"), [
    (False, ("c", "b", "a"), {"local:a": 101, "local:b": 101, "local:c": 101}),
    (True, ("c", "a"), {"local:earlier": 100, "local:a": 101, "local:c": 101}),
])
def test_rule_counts_same_timestamp_peers_once_and_keeps_their_recorded_times(
    tmp_path, earlier, group_ids, evidence,
):
    db = tmp_path / "ops.sqlite3"
    group = [_event(event_id, timestamp=101) for event_id in group_ids]
    with _local(_intake(db, workspace=True)) as client:
        if earlier:
            prior = client.post(ENDPOINT, json=_event("earlier", timestamp=100), headers=ORIGIN)
            assert prior.json()["alert_ids"] == []
        response = client.post(BATCH, json={"events": group}, headers=ORIGIN)
        assert response.status_code == 200
        receipts = response.json()["results"]
        assert [alert for r in receipts for alert in r["alert_ids"]] == ["local:a:failures"]
        assert all(r["status"] == "scored" and r["detector"]["warm_up"] for r in receipts)
        detail = client.get("/api/ops/alerts/local:a:failures").json()
        assert {e["id"]: e["timestamp"] for e in detail["events"]} == evidence
        assert "same timestamp" in detail["alert"]["reason"]

        again = client.post(BATCH, json={"events": group[::-1]}, headers=ORIGIN)
        assert again.json()["results"] == [{**r, "duplicate": True} for r in receipts[::-1]]
        later = client.post(ENDPOINT, json=_event("later", timestamp=102), headers=ORIGIN)
        assert later.json()["alert_ids"] == []
        assert client.get("/api/ops/workspace").json()["summary"]["alerts"] == 8


@pytest.mark.skipif(not (MODEL / "model.pt").is_file(), reason="trained inference bundle absent")
def test_trained_intake_and_windowed_rule_survive_restarts_without_duplicate_alerts(tmp_path):
    db = tmp_path / "ops.sqlite3"
    with _local(_intake(db, workspace=True)) as client:
        first = client.post(ENDPOINT, json=_event("first"), headers=ORIGIN)
        assert first.status_code == 200
        body = first.json()
        assert body["status"] == "scored"
        assert body["alert_ids"] == []
        assert body["detector"]["model"] == "tgn"
        assert body["detector"]["warm_up"] is True
        assert 0 <= body["detector"]["score"] <= 1
        second = client.post(ENDPOINT, json=_event("second"), headers=ORIGIN)
        assert second.json()["alert_ids"] == []

    with _local(_intake(db, workspace=True)) as client:
        third = client.post(ENDPOINT, json=_event("third"), headers=ORIGIN)
        assert third.status_code == 200
        decision = third.json()
        assert decision["duplicate"] is False
        assert len(decision["alert_ids"]) == 1
        assert decision["event_id"] == "local:third"
        duplicate = client.post(ENDPOINT, json=_event("third"), headers=ORIGIN)
        assert duplicate.status_code == 200
        assert duplicate.json() == {**decision, "duplicate": True}
        assert client.post(ENDPOINT, json=_event("third", outcome="success"),
                           headers=ORIGIN).status_code == 409
        fourth = client.post(ENDPOINT, json=_event("fourth"), headers=ORIGIN)
        assert fourth.json()["alert_ids"] == []

        inbox = client.get("/api/ops/workspace").json()
        assert inbox["summary"]["alerts"] == 8
        inserted = [a for a in inbox["alerts"] if a["id"] == decision["alert_ids"][0]]
        assert len(inserted) == 1
        detail = client.get(f"/api/ops/alerts/{inserted[0]['id']}").json()
        assert detail["alert"]["detector"] == "Repeated authentication failures"
        assert detail["alert"]["score"] is None
        assert {e["id"] for e in detail["events"]} == {"local:first", "local:second", "local:third"}


@pytest.mark.skipif(not (MODEL / "model.pt").is_file(), reason="trained inference bundle absent")
def test_failure_rule_does_not_mix_accounts_unknown_outcomes_or_stale_history(tmp_path):
    db = tmp_path / "ops.sqlite3"
    with _local(_intake(db, workspace=True)) as client:
        initial = client.get("/api/ops/workspace").json()["summary"]
        observations = [
            _event("old", timestamp=100),
            _event("one", timestamp=401),
            _event("other-account", timestamp=402, account="someone else"),
            _event("unknown", timestamp=403, outcome="unknown"),
            _event("two", timestamp=404),
            _event("late", timestamp=400),
        ]
        statuses = []
        for observation in observations:
            response = client.post(ENDPOINT, json=observation, headers=ORIGIN)
            assert response.status_code == 200
            assert response.json()["alert_ids"] == []
            statuses.append(response.json()["status"])
            if observation["outcome"] == "unknown":
                assert response.json()["visible_in_workspace"] is True
        assert statuses == ["scored", "scored", "scored", "unscored", "scored", "quarantined"]
        assert response.json()["reason"] == "timestamp group already finalized"
        workspace = client.get("/api/ops/workspace").json()
        assert workspace["summary"]["events"] == initial["events"] + 5
        assert workspace["summary"]["alerts"] == initial["alerts"]
        host = client.get("/api/ops/hosts/workstation-local").json()
        assert "local:late" not in {event["id"] for event in host["events"]}


@pytest.mark.skipif(not (MODEL / "model.pt").is_file(), reason="trained inference bundle absent")
def test_intake_recovers_an_unpublished_entry_on_restart(tmp_path):
    db = tmp_path / "ops.sqlite3"
    db.mkdir()  # Force a write failure after StreamEngine commits without mocking either store.
    with _local(_intake(db)) as client:
        failed = client.post(ENDPOINT, json=_event("not-yet-published"), headers=ORIGIN)
        assert failed.status_code == 503
    db.rmdir()
    with _local(_intake(db, workspace=True)) as client:
        host = client.get("/api/ops/hosts/workstation-local").json()
        assert [e["id"] for e in host["events"]] == ["local:not-yet-published"]
        retry = client.post(ENDPOINT, json=_event("not-yet-published"), headers=ORIGIN)
        assert retry.json()["duplicate"] is True


def test_packaged_replay_contains_exact_flags_and_a_connected_sample():
    assert SEED.exists(), "the demo must include a bounded replay without needing raw LANL files"
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    events = {e["id"]: e for e in seed["events"]}
    assert seed["schema"] == 1
    assert set(a["id"] for a in seed["alerts"]) == ARCHIVE_IDS
    assert len(seed["alerts"]) == 7
    assert 40 <= len(events) == len(seed["events"]) <= 160
    assert len({e[key] for e in events.values() for key in ("source", "destination")}) >= 24
    for alert in seed["alerts"]:
        event = events[alert["event_id"]]
        assert event["id"] == alert["id"]
        for key in ("source", "destination", "timestamp", "origin", "time_kind"):
            assert event[key] == alert[key]
        contextual = [events[ref] for ref in alert["evidence_event_ids"] if ref != event["id"]]
        assert contextual
        assert all(0 < event["timestamp"] - other["timestamp"] <= 3600 for other in contextual)
        assert any({event["source"], event["destination"]}
                   & {other["source"], other["destination"]} for other in contextual)


@pytest.mark.skipif(not (ROOT / "data/processed/lanl/test.parquet").is_file(),
                    reason="original verified LANL parquet is optional for the packaged demo")
def test_export_reproduces_packaged_replay_and_preserves_observations():
    import polars as pl

    from scripts.prepare_ops_replay import build_replay

    seed = json.loads(SEED.read_text(encoding="utf-8"))
    assert build_replay(ROOT) == seed
    event_ids = {int(e["id"]) for e in seed["events"]}
    parquet = pl.read_parquet(ROOT / "data/processed/lanl/test.parquet")
    observations = {
        str(r["event_id"]): r
        for r in parquet.filter(pl.col("event_id").is_in(event_ids)).iter_rows(named=True)
    }
    for event in seed["events"]:
        actual = observations[event["id"]]
        assert event["timestamp"] == actual["timestamp"]
        assert event["source"] == actual["source_host"]
        assert event["destination"] == actual["destination_host"]
        assert event["account"] == actual["source_user"]
        assert event["protocol"] == actual["authentication_type"]
        assert event["outcome"] == {True: "success", False: "failure", None: "unknown"}[
            actual["success"]
        ]
