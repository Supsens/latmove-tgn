import importlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ORIGIN = "http://127.0.0.1:8024"
PATH = "/api/ops/alerts/101"


def store_module():
    try:
        return importlib.import_module("scripts.ops_store")
    except ModuleNotFoundError as exc:
        if exc.name != "scripts.ops_store":
            raise
        pytest.fail("The operational evidence store is not yet implemented")


def event(eid, ts, src, dst):
    return dict(id=eid, timestamp=ts, source=src, destination=dst, origin="LANL replay",
                account=None, protocol="Kerberos", outcome="success", time_kind="elapsed")


def alert(row):
    return dict(id=row["id"], event_id=row["id"], timestamp=row["timestamp"],
                source=row["source"], destination=row["destination"], origin=row["origin"],
                title="Authentication requires review", reason="Flagged by saved detector")


@pytest.fixture
def workspace(tmp_path):
    db = tmp_path / "ops" / "reviews.sqlite"
    rows = [event("101", 5020, "C1", "C2"), event("100", 5010, "C1", "C2"),
            event("99", 5000, "C2", "C2"), event("98", 4999, "X", "Y")]
    case = {**alert(rows[0]), "evidence_event_ids": ["100", "101"],
            "detector": "Archived TGN", "score": 0.9, "threshold": 0.8}
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps(dict(schema=1, source="archive", events=rows, alerts=[case])))
    return db, seed


def client_for(db, seed, peer="127.0.0.1", legacy_db=None):
    app = FastAPI()
    app.include_router(store_module().create_ops_router(db=db, seed=seed, legacy_db=legacy_db))
    return TestClient(app, base_url=ORIGIN, client=(peer, 12345))


def review(client, **overrides):
    data = dict(status="closed", note="  Confirmed routine maintenance.  ", assignee=" Analyst ",
                expected_revision=0)
    return client.post(PATH + "/review", json={**data, **overrides}, headers={"Origin": ORIGIN})


def test_workspace_counts_unique_events_including_self_loops_and_unalerted_hosts(workspace):
    with client_for(*workspace) as client:
        reply = client.get("/api/ops/workspace")
        assert reply.status_code == 200 and reply.headers["cache-control"] == "no-store"
        body = reply.json()
        assert body["summary"] == dict(alerts=1, open=1, closed=0, escalated=0, in_review=0,
                                       hosts=4, links=3, events=4)
        assert body["activity"] == []
        c2 = client.get("/api/ops/hosts/C2").json()
        assert c2["host"] == {"id": "C2", "event_count": 3, "alert_count": 1}
        assert [e["id"] for e in c2["events"]] == ["101", "100", "99"]
        assert [a["id"] for a in c2["alerts"]] == ["101"]
        assert {"source": "C1", "destination": "C2", "event_count": 2,
                "alert_count": 1} in body["links"]
        assert client.get("/api/ops/hosts/unknown").status_code == 404
        assert client.get("/api/ops/alerts/unknown").status_code == 404


def test_case_sequence_only_joins_earlier_directed_evidence_and_keeps_entry_unknown(workspace):
    db, seed = workspace
    anchor = event("trigger", 7200, "M", "D")
    before = [event("early", 3600, "A", "M"), event("later", 7199, "A", "M")]
    rejected = [event("tie", 7200, "B", "M"), event("future", 7201, "C", "M"),
                event("old", 3599, "E", "M"), event("reverse", 7190, "M", "Q"),
                event("cycle", 7180, "D", "M"), event("loop", 7170, "M", "M")]
    unlinked = event("not-in-case", 7100, "Z", "M")
    case = {**alert(anchor), "evidence_event_ids":
            ["later", "early", "later", *[e["id"] for e in rejected]]}
    with client_for(db, seed) as client:
        store_module().append_ops_evidence(db, [anchor, *rejected, *before, unlinked], [case])
        detail = client.get("/api/ops/alerts/trigger").json()
        expected = {"initial_access": "unknown", "window_seconds": 3600,
                    "trigger_event_id": "trigger",
                    "predecessor_event_ids": ["early", "later"]}
        assert detail.get("sequence_context") == expected
        assert client.get("/api/ops/alerts/trigger/export").json()["sequence_context"] == expected
        assert client.get(PATH).json()["sequence_context"]["predecessor_event_ids"] == []


def test_explicit_case_evidence_and_export_include_clock_and_preserved_review(workspace):
    with client_for(*workspace) as client:
        detail = client.get(PATH).json()
        assert detail["history"] == []
        assert [e["id"] for e in detail["events"]] == ["100", "101"]
        assert detail["events"][1]["time_kind"] == "lanl_elapsed_seconds"
        assert detail["alert"]["detector"] == "Archived TGN"
        assert (detail["alert"]["score"], detail["alert"]["threshold"]) == (0.9, 0.8)
        assert review(client).json()["alert"]["revision"] == 1
    with client_for(*workspace) as client:
        export = client.get(PATH + "/export")
        assert "attachment;" in export.headers["content-disposition"]
        assert export.json() == client.get(PATH).json()
        item = export.json()["history"][0]
        assert (item["note"], item["status"], item["assignee"]) == (
            "Confirmed routine maintenance.", "closed", "Analyst",
        )
        assert item["created_at"]
        listing = client.get("/api/ops/workspace").json()
        assert listing["activity"] == [item]
        assert listing["summary"]["closed"] == 1 and listing["summary"]["events"] == 4
        reopened = review(client, expected_revision=1, status="open", note="New evidence")
        assert reopened.status_code == 200
        assert [r["revision"] for r in client.get(PATH).json()["history"]] == [1, 2]


@pytest.mark.parametrize("data", [
    {"note": "   "}, {"note": "n" * 1001}, {"assignee": "a" * 81},
    {"status": "benign"}, {"expected_revision": True}, {"bogus": "field"},
])
def test_bad_reviews_do_not_enter_audit(workspace, data):
    with client_for(*workspace) as client:
        assert review(client, **data).status_code == 422
        assert client.get(PATH).json()["history"] == []


@pytest.mark.parametrize("peer, origin", [
    ("127.0.0.1", None), ("127.0.0.1", "http://localhost:8024"),
    ("127.0.0.1", "http://127.0.0.1:8025"), ("203.0.113.1", ORIGIN),
])
def test_requires_local_peer_and_exact_origin(workspace, peer, origin):
    with client_for(*workspace, peer=peer) as client:
        reply = client.post(PATH + "/review", headers={"Origin": origin} if origin else {},
                            json=dict(status="open", note="Untrusted", assignee="A",
                                      expected_revision=0))
        assert reply.status_code == 403
        assert client.get(PATH).json()["history"] == []


def test_two_simultaneous_reviews_cannot_overwrite_notes(workspace):
    with client_for(*workspace) as client:
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda n: review(client, note=n), ["tab1", "tab2"]))
        assert sorted(r.status_code for r in results) == [200, 409]
        assert len(client.get(PATH).json()["history"]) == 1


def test_live_batch_is_atomic_idempotent_and_cannot_replace_existing_evidence(workspace):
    db, seed = workspace
    live = {**event("sensor-1", 1700000001, "PC1", "PC2"), "origin": "Local sensor",
            "time_kind": "unix_seconds"}
    append = store_module().append_ops_evidence
    with client_for(db, seed) as client:
        case = alert(live)
        assert append(db, [live], [case]) == {"events": 1, "alerts": 1}
        assert append(db, [live], [case]) == {"events": 0, "alerts": 0}
        for invalid in [{**case, "destination": "other"}, {**case, "event_id": "missing"},
                        {**case, "evidence_event_ids": ["101"]}]:
            with pytest.raises(ValueError):
                append(db, [{**live, "id": "sensor-2"}], [invalid])
        with pytest.raises(ValueError):
            append(db, [{**live, "source": "silently-changed"}], [])
        data = client.get("/api/ops/workspace").json()
        assert data["summary"]["events"] == 5 and data["summary"]["alerts"] == 2
        assert client.get("/api/ops/alerts/sensor-1").json()["alert"]["time_kind"] == "unix_seconds"


def test_imports_only_matching_legacy_run_without_mutating_its_notes(workspace):
    db, seed = workspace
    legacy = seed.parent / "legacy.sqlite"
    with closing(sqlite3.connect(legacy)) as old, old:
        old.execute("CREATE TABLE analyst_reviews(id INTEGER PRIMARY KEY, run_id, case_id,"
                    "revision, status, note, timestamp)")
        old.executemany("INSERT INTO analyst_reviews VALUES(NULL,?,?,?,?,?,?)", [
            ("tgn-s42-b1000-64ec36fb7d", "101", 1, "benign", "Historical note", "2026-01-01"),
            ("other", "101", 1, "escalated", "Different run", "2026-01-01"),
        ])
    for _ in range(2):
        with client_for(db, seed, legacy_db=legacy) as client:
            data = client.get(PATH).json()
            assert data["alert"]["status"] == "closed"
            assert [r["note"] for r in data["history"]] == ["Historical note"]
    with closing(sqlite3.connect(legacy)) as old:
        assert old.execute("SELECT status FROM analyst_reviews ORDER BY id").fetchall() == [
            ("benign",), ("escalated",),
        ]


def test_source_filter_separates_identical_host_labels_events_alerts_and_notes(workspace):
    db, seed = workspace
    live = {**event("local:01", 1700000001, "C1", "C2"), "origin": "Local intake",
            "time_kind": "unix_seconds"}
    scoped = {"origin": "Local intake"}
    with client_for(db, seed) as client:
        assert review(client).is_success
        store_module().append_ops_evidence(db, [live], [alert(live)])
        all_sources = client.get("/api/ops/workspace").json()
        assert all_sources["origins"] == ["LANL replay", "Local intake"]
        assert all_sources["origin"] is None
        data = client.get("/api/ops/workspace", params=scoped).json()
        assert data["origins"] == all_sources["origins"]
        assert data["origin"] == "Local intake"
        assert data["summary"] == dict(alerts=1, open=1, closed=0, escalated=0, in_review=0,
                                       hosts=2, links=1, events=1)
        assert data["activity"] == []
        assert data["links"] == [{"source": "C1", "destination": "C2", "event_count": 1,
                                  "alert_count": 1}]
        assert [a["id"] for a in data["alerts"]] == ["local:01"]
        local_host = client.get("/api/ops/hosts/C2", params=scoped).json()
        assert local_host["origin"] == "Local intake"
        assert local_host["origins"] == all_sources["origins"]
        assert [a["id"] for a in local_host["events"]] == ["local:01"]
        assert [a["id"] for a in local_host["alerts"]] == ["local:01"]
        assert client.get("/api/ops/hosts/X", params=scoped).status_code == 404
        replay = client.get("/api/ops/workspace", params={"origin": "LANL replay"}).json()
        assert [r["alert_id"] for r in replay["activity"]] == ["101"]
