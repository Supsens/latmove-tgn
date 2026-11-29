"""Local pilot smoke and recovery on generated aliases only."""

import json
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from scripts.tracepoint import create_app
from scripts import tracepoint_pilot as pilot


def _auth(number, timestamp, *, source="H-01", destination="H-02", outcome="failure"):
    return dict(event_id=f"evt-{number}", timestamp=timestamp, source=source,
                destination=destination, account="U-01", protocol="Kerberos", outcome=outcome)


def _encode(*rows):
    return "".join(json.dumps(row) + "\n" for row in rows)


def _publish(root, name, text):
    spool = root / "spool"
    staged = spool / (name + ".part")
    staged.write_text(text, encoding="utf-8")
    staged.rename(spool / name)


def _wait(client, count):
    expires = time.monotonic() + 10
    while time.monotonic() < expires:
        data = client.get("/api/ops/readiness").json()
        if data["source"]["rows_seen"] == count:
            return data
        time.sleep(.08)
    pytest.fail(f"Spool did not account for {count} observations: {data}")


def _pilot(root):
    return TestClient(create_app(pilot_dir=root, pilot_consent=True),
                      base_url="http://127.0.0.1", client=("127.0.0.1", 54211))


def test_pilot_has_empty_private_workspace_and_no_legacy_model(tmp_path):
    root = tmp_path / "approved"
    with pytest.raises(ValueError, match="opt in"):
        create_app(pilot_dir=root)
    assert not root.exists()
    with _pilot(root) as client:
        workspace = client.get("/api/ops/workspace").json()
        assert workspace["mode"] == "pilot"
        assert workspace["summary"]["alerts"] == workspace["summary"]["events"] == 0
        status = client.get("/api/ops/readiness").json()
        assert status["source"]["state"] == "waiting"
        assert status["model"] == {"status": "unavailable", "id": None, "sha256": None,
                                   "warm_up": None}
        assert client.get("/api/ops/example-log").status_code == 404
        assert client.post("/api/ops/ingest", json={}).status_code == 404
        assert client.get("/api/ops/health").json()["mode"] == "pilot"


def test_restart_rotation_reconciles_duplicates_conflicts_rejects_and_preserves_review(tmp_path):
    root = tmp_path / "approved"
    ts = int(time.time()) - 60
    first = _auth(1, ts + 1)
    with _pilot(root) as client:
        _publish(root, "part-001.jsonl", _encode(
            _auth(0, ts, source="H-03", destination="H-01", outcome="success"),
            first, _auth(2, ts + 1), _auth(3, ts + 2),
        ))
        receipt = _wait(client, 4)
        assert receipt["source"]["delivered"] == 4
        assert receipt["source"]["state"] == "fresh"
        assert receipt["source"]["watermark"] == ts + 2
        case_id = client.get("/api/ops/workspace").json()["alerts"][0]["id"]
        case = client.get(f"/api/ops/alerts/{case_id}").json()
        assert case["alert"]["detector"] == "Rule · 3 failures / 5 min"
        assert case["sequence_context"]["predecessor_event_ids"] == ["pilot:evt-0"]
        assert {e["id"] for e in case["events"]} == {f"pilot:evt-{i}" for i in range(4)}
        assert all(e["available_at"] >= ts and e["source_ref"].startswith("spool:")
                   for e in case["events"])
        review = client.post(f"/api/ops/alerts/{case_id}/review",
                             headers={"Origin": "http://127.0.0.1"},
                             json=dict(status="in_review", note="Needs corroboration",
                                       assignee="Analyst-01", expected_revision=0))
        assert review.status_code == 200
    (root / "spool" / "part-001.jsonl").unlink()  # A completed source can be rotated away.
    with _pilot(root) as client:
        _publish(root, "part-002.jsonl", _encode(
            first, {**first, "destination": "H-04"}, _auth(4, ts + 86_400),
            _auth(5, ts - 120, source="H-04"), {**_auth(6, ts + 6), "raw": "never-store"},
        ) + "{malformed}\n")
        state = _wait(client, 10)["source"]
        assert state["delivered"] == 5
        assert state["duplicates"] == 1
        assert state["conflicts"] == 1
        assert state["rejects"] == 3
        assert state["out_of_order"] == 1
        assert state["watermark"] == ts + 2
        exported = client.get(f"/api/ops/alerts/{case_id}/export").json()
        assert len(exported["history"]) == 1
        assert exported["history"][0]["assignee"] == "Analyst-01"
        assert exported["history"][0]["note"] == "[omitted from pilot export]"
        assert b"never-store" not in (root / "operations.sqlite").read_bytes()
        assert client.get("/api/ops/workspace").json()["summary"]["alerts"] == 1


def test_incomplete_publication_waits_and_a_changed_completed_name_is_flagged(tmp_path):
    root = tmp_path / "approved"
    ts = int(time.time()) - 30
    with _pilot(root) as client:
        incomplete = _encode(_auth(1, ts)).rstrip("\n")
        _publish(root, "part-001.jsonl", incomplete)
        expires = time.monotonic() + 10
        while time.monotonic() < expires:
            status = client.get("/api/ops/readiness").json()
            if status["source"]["blocked_files"]:
                break
            time.sleep(.08)
        assert status["source"]["blocked_files"] == 1
        assert status["source"]["rows_seen"] == 0
        (root / "spool" / "part-001.jsonl").unlink()
        _publish(root, "part-001.jsonl", incomplete + "\n")
        _wait(client, 1)
        (root / "spool" / "part-001.jsonl").write_text(_encode(_auth(2, ts)), encoding="utf-8")
        expires = time.monotonic() + 10
        while time.monotonic() < expires:
            status = client.get("/api/ops/readiness").json()
            if status["source"]["blocked_files"]:
                break
            time.sleep(.08)
        assert status["source"]["blocked_files"] == 1
        assert status["source"]["rows_seen"] == 1


def test_pilot_never_adopts_demo_journal(tmp_path):
    root = tmp_path / "approved"
    root.mkdir()
    with TestClient(create_app(db_path=root / "operations.sqlite"),
                    base_url="http://127.0.0.1") as client:
        assert client.get("/api/ops/workspace").json()["summary"]["alerts"] > 0
    with pytest.raises(ValueError, match="not a pilot journal"):
        with _pilot(root):
            pass


def test_cold_backup_and_restore_preserve_checkpoint_identity(tmp_path):
    root = tmp_path / "approved"
    with _pilot(root) as client:
        _publish(root, "segment-101.jsonl", _encode(_auth(1, int(time.time())-60)))
        _wait(client, 1)
    restored = tmp_path / "restored"
    shutil.copytree(root, restored)
    with _pilot(restored) as client:
        _publish(restored, "segment-102.jsonl", _encode(_auth(2, int(time.time())-55)))
        source = _wait(client, 2)["source"]
        assert source["blocked_files"] == 0
        assert source["delivered"] == 2


def test_sqlite_write_failure_rolls_back_the_whole_file_checkpoint(tmp_path):
    root = tmp_path / "approved"
    with _pilot(root) as client, closing(sqlite3.connect(root / "operations.sqlite")) as db:
        with db:
            db.execute("""CREATE TRIGGER injected_storage_failure BEFORE INSERT ON ops_events
                WHEN NEW.id='pilot:evt-2' BEGIN SELECT RAISE(ABORT,'injected write failure'); END""")
        ts = int(time.time()) - 10
        _publish(root, "segment-201.jsonl", _encode(_auth(1, ts), _auth(2, ts)))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = client.get("/api/ops/readiness").json()
            if status["storage"] == "blocked":
                break
            time.sleep(.08)
        assert status["storage"] == "blocked"
        assert status["source"]["rows_seen"] == 0
        assert client.get("/api/ops/workspace").json()["summary"]["events"] == 0
        with db:
            db.execute("DROP TRIGGER injected_storage_failure")
        assert _wait(client, 2)["source"]["delivered"] == 2


def test_stale_readiness_does_not_become_fresh_on_duplicate(tmp_path, monkeypatch):
    now = int(time.time())
    clock = SimpleNamespace(time=lambda: now)
    monkeypatch.setattr(pilot, "time", clock)
    root = tmp_path / "approved"
    with _pilot(root) as client:
        row = _auth(1, now - 80)
        _publish(root, "segment-301.jsonl", _encode(row))
        ready = _wait(client, 1)["source"]
        assert ready["state"] == "fresh"
        assert ready["event_lag_seconds"] == 80
        clock.time = lambda: now + 121
        _publish(root, "segment-302.jsonl", _encode(row))
        ready = _wait(client, 2)["source"]
        assert ready["state"] == "stale"
        assert ready["duplicates"] == 1
        assert ready["last_arrival"] == now


def test_opt_in_legacy_shadow_replay_uses_real_warmup_and_never_creates_cases(tmp_path):
    root = tmp_path / "approved"
    (root / "spool").mkdir(parents=True)
    now = int(time.time()) - 60
    observations = [_auth(i, now + i // 100, source=f"H-{i % 10:02d}",
                          destination=f"H-{(i + 1) % 10:02d}",
                          outcome="unknown" if i == 1100 else "success")
                    for i in range(1101)]
    _publish(root, "segment-401.jsonl", _encode(*observations))
    cmd = [sys.executable, "-B", "-m", "scripts.tracepoint", "--pilot-dir", str(root),
           "--legacy-auth-shadow-replay", "segment-401.jsonl"]
    refused = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert refused.returncode == 2
    scored = subprocess.run([*cmd, "--accept-sanitized-input"], capture_output=True,
                            text=True, timeout=60)
    assert scored.returncode == 0, scored.stderr
    status = json.loads(scored.stdout)
    assert status["model_id"] == "legacy-auth-only-tgn-s42"
    assert status["bundle_sha256"] == "60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82"
    assert status["input_rows"] == 1101 and status["scored"] == 1100
    assert status["warm_up_scored"] == 1000 and status["post_warm_up_scored"] == 100
    assert status["unknown_outcomes"] == 1 and status["case_writes"] == 0
    assert 0 <= status["post_warm_up_score_min"] <= status["post_warm_up_score_max"] <= 1
    assert list(root.iterdir()) == [root / "spool"]
