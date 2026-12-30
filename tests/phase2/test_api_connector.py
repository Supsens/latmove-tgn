import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from latmove_tgn.api.live_app import create_app
from latmove_tgn.api.live_routes import live_router
from latmove_tgn.connectors.forwarder import ArchiveForwarder
from latmove_tgn.connectors.wazuh import normalize, timestamp
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import StreamEngine


def ssh_record():
    return {"timestamp": "2026-11-11T08:00:00.000+00:00", "id": "native-1",
            "agent": {"name": "ssh-target"}, "manager": {"name": "manager"},
            "decoder": {"name": "sshd"}, "data": {"srcip": "10.0.0.7", "dstuser": "alice"},
            "full_log": "sshd: Accepted publickey for alice from 10.0.0.7 port 4321 ssh2"}


def test_wazuh_endpoints_precision_and_unresolved_rejection():
    record = ssh_record()
    event = normalize(record, environment="lab", producer="manager", fallback_id="fallback")
    assert event.source_host == "10.0.0.7"
    assert event.destination_host == "ssh-target"
    assert event.external_event_id == "manager:native-1"
    assert event.timestamp_resolution_us == 1000
    windows = {"data": {"win": {"system": {"eventID": "4625", "computer": "dc-1",
        "systemTime": "2026-11-11T08:00:00.1234560Z"}, "eventdata": {
        "ipAddress": "10.0.0.8", "targetUserName": "bob", "logonType": "3"}}}}
    event = normalize(windows, environment="lab", producer="manager", fallback_id="fallback")
    assert event.outcome == "failure" and event.destination_host == "dc-1"
    assert event.event_time_us % 1_000_000 == 123456
    record["data"]["srcip"] = "-"
    with pytest.raises(ValueError, match="resolved"):
        normalize(record, environment="lab", producer="manager", fallback_id="fallback")
    with pytest.raises(ValueError, match="timezone"):
        timestamp("2026-11-11T08:00:00")


def test_authenticated_ingestion_read_only_clients_and_sse_resume(
        tmp_path, bundle_dir, event_factory):
    engine = StreamEngine(tmp_path / "api.sqlite", InferenceBundle(bundle_dir), "lab",
                          lateness_seconds=0, clock=lambda: 1000)
    app = create_app(engine=engine, write_token="writer", read_token="reader")
    write, read = {"Authorization": "Bearer writer"}, {"Authorization": "Bearer reader"}
    with TestClient(app) as client:
        event = event_factory().model_dump()
        assert client.post("/live/events", json=event).status_code == 401
        assert client.post("/live/events", json=event, headers=read).status_code == 401
        assert client.post("/live/events", json=event, headers=write).status_code == 202
        assert client.post("/live/events", json=event, headers=write).json()["duplicate"]
        invalid = client.post("/live/events", json={**event, "label": 0}, headers=write)
        assert invalid.status_code == 422
        engine.process_ready()
        event["external_event_id"], event["event_time_us"] = "b", 991_000_000
        client.post("/live/events", json=event, headers=write)
        engine.process_ready()
        first = client.get("/live/decisions", headers=read).json()
        assert len(first) == 2
        assert client.get("/live/decisions", headers=read).json() == first
        assert engine.bundle.features.total_events == 2
        assert len(client.get("/live/decisions?after=1", headers=read).json()) == 1
        invalid_cursor = client.get("/live/stream", headers={**read, "Last-Event-ID": "999"})
        assert invalid_cursor.status_code == 409

        async def inspect_sse():
            router = live_router(engine, "writer", "reader")
            route = next(r for r in router.routes if getattr(r, "path", "") == "/live/stream")
            class Request:
                async def is_disconnected(self):
                    return False
            response = await route.endpoint(Request(), after=0, last_event_id="1",
                                            authorization="Bearer reader")
            iterator = response.body_iterator
            assert await anext(iterator) == "retry: 1000\n\n"
            frame = await anext(iterator)
            assert "id: 2\n" in frame and '"event_id": 2' in frame
            await iterator.aclose()
        asyncio.run(inspect_sse())


def test_forwarder_retry_partial_line_restart_and_rename(tmp_path):
    archive, journal = tmp_path / "archives.json", tmp_path / "cursor.sqlite"
    record = ssh_record()
    record.pop("id")  # Stable native-ID-free generation + byte-offset strategy.
    line = (json.dumps(record) + "\n").encode()
    archive.write_bytes(line + line[:30])
    calls, unavailable = [], [True]
    def send(request):
        calls.append(json.loads(request.content))
        return httpx.Response(503 if unavailable[0] else 202, json={"status": "pending"})
    client = httpx.Client(transport=httpx.MockTransport(send))
    def forwarder():
        return ArchiveForwarder(archive, journal, "http://test", "writer", "lab", "manager",
                                client=client)
    worker = forwarder()
    with pytest.raises(httpx.HTTPStatusError):
        worker.step()
    worker.close()
    unavailable[0] = False
    worker = forwarder()
    assert worker.step()
    assert calls[0]["external_event_id"] == calls[1]["external_event_id"]
    assert not worker.step()  # Partial line never acknowledged.
    with archive.open("ab") as handle:
        handle.write(line[30:])
    assert worker.step()
    assert calls[2]["external_event_id"] != calls[1]["external_event_id"]
    # Close first on Windows; restarting also exercises inode lookup after rename.
    worker.close()
    archive.rename(tmp_path / "archives.json.1")
    archive.write_bytes(line)
    worker = forwarder()
    assert worker.step()  # Drain old generation and move cursor to new file.
    assert worker.step()
    assert calls[3]["external_event_id"] != calls[1]["external_event_id"]
    worker.close()
    client.close()


def test_copy_truncate_fails_and_unresolved_records_are_journalled(tmp_path):
    archive = tmp_path / "archives.json"
    record = ssh_record()
    record["data"]["srcip"] = "-"
    archive.write_text(json.dumps(record) + "\n")
    worker = ArchiveForwarder(archive, tmp_path / "cursor.sqlite", "http://test", "token",
                              "lab", "manager")
    try:
        assert worker.step()
        assert worker.db.execute("SELECT count(*) FROM rejected").fetchone()[0] == 1
        archive.write_text("")
        with pytest.raises(RuntimeError, match="copy-truncate"):
            worker.step()
    finally:
        worker.close()
