"""Cross-layer guarantees for the operations launcher; all writes go to pytest's DB."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.tracepoint import create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def console(tmp_path):
    app = create_app(db_path=tmp_path / "cases.sqlite")
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50001)) as client:
        yield client


def test_ops_launches_with_actual_seed_but_without_publishing_paper(console):
    assert console.get("/").status_code == 200
    assert "Tracepoint" in console.get("/").text
    assert console.get("/api/ops/health").json()["service"] == "tracepoint"
    summary = console.get("/api/ops/workspace").json()["summary"]
    assert summary["hosts"] >= 16
    assert summary["alerts"] == 7
    assert summary["events"] > summary["alerts"]
    for path in ("/results", "/exports", "/api/evidence", "/assets/results.html",
                 "/assets/tests/model.test.mjs", "/assets/seed.json", "/runtime/"):
        assert console.get(path).status_code == 404, path


def test_workspace_rejects_untrusted_host_and_foreign_origin(console):
    assert console.get("/api/ops/workspace", headers={"Host": "outside.invalid"}).status_code == 400
    for uri in ("/api/ops/ingest", "/api/ops/alerts/12428700/review"):
        response = console.post(uri, json={}, headers={"Origin": "https://outside.invalid"})
        assert response.status_code == 403


def test_changed_bundled_evidence_is_not_presented_as_verified(tmp_path):
    from scripts.tracepoint import SEED, verify_shipped_evidence

    changed = json.loads(SEED.read_text(encoding="utf-8"))
    changed["events"][0]["account"] = "silent substitution"
    copy = tmp_path / "replay.json"
    copy.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="fingerprint"):
        verify_shipped_evidence(copy)


def test_case_history_survives_full_app_restart_without_reseeding(tmp_path):
    db = tmp_path / "independent.sqlite"
    def client():
        return TestClient(create_app(db_path=db), base_url="http://127.0.0.1",
                          client=("127.0.0.1", 50050))

    with client() as first:
        path = "/api/ops/alerts/12428700"
        payload = {"status": "in_review", "assignee": "Case analyst",
                   "note": "Compared the source and destination history.", "expected_revision": 0}
        assert first.post(path + "/review", json=payload,
                          headers={"Origin": "http://127.0.0.1"}).is_success
    with client() as second:
        assert second.get(path).json()["alert"]["revision"] == 1
        assert second.get("/api/ops/workspace").json()["summary"]["in_review"] == 1
        exported = second.get(path + "/export")
        assert exported.is_success
        assert payload["note"] in json.dumps(exported.json())


def test_launcher_distinguishes_practice_journal_from_normal_and_matches_restart(tmp_path):
    ids = []
    for path in ("actual.sqlite", "practice.sqlite", "actual.sqlite"):
        with TestClient(create_app(db_path=tmp_path / path), base_url="http://127.0.0.1") as client:
            receipt = client.get("/api/ops/health").json()
            assert str(tmp_path) not in json.dumps(receipt)
            ids.append(receipt.get("journal_id"))
    assert ids[0] and ids[0] == ids[2] and ids[0] != ids[1]


def test_installed_runtime_needs_no_project_research_archives_or_paper(tmp_path):
    """The checkout's installed Python library plus just the operational files suffice."""
    (tmp_path / "scripts").mkdir()
    for module in ("tracepoint", "ops_store", "ops_ingest", "windows_export"):
        shutil.copyfile(ROOT / "scripts" / f"{module}.py", tmp_path / "scripts" / f"{module}.py")
    minimal_tree = (
        "demo/ops-console", "demo/ops-data", "artifacts/windows-trained-prototype/bundle",
    )
    for folder in minimal_tree:
        shutil.copytree(ROOT / folder, tmp_path / folder)
    cmd = """
from pathlib import Path
from fastapi.testclient import TestClient
from scripts.tracepoint import create_app, ROOT
assert ROOT == Path.cwd()
assert not any((ROOT / p).exists() for p in ('paper', 'results', 'data', 'artifacts/runs'))
with TestClient(create_app(), base_url='http://127.0.0.1', client=('127.0.0.1', 30020)) as c:
    assert c.get('/').is_success and c.get('/assets/app.mjs').is_success
    assert c.get('/api/ops/workspace').json()['summary']['hosts'] == 64
    body = dict(event_id='installed-runtime', source='A', destination='B', account='alias',
                protocol='Kerberos', outcome='success')
    r = c.post('/api/ops/ingest', headers={'Origin':'http://127.0.0.1'}, json=body)
    assert r.is_success and r.json()['visible_in_workspace'] and r.json()['detector']['warm_up']
"""
    subprocess.run([sys.executable, "-c", cmd], cwd=tmp_path, timeout=90, check=True)


def test_optional_example_preserves_sanitized_fixture_and_does_not_write_records(console):
    reference = json.loads((ROOT / "artifacts/windows-trained-prototype/fixture.json").read_text())
    response = console.get("/api/ops/example-log")
    assert response.is_success
    rows = [json.loads(line) for line in response.text.splitlines()]
    assert len(rows) == len(reference) == 5
    for row, original in zip(rows, reference, strict=True):
        assert (row["timestamp"], row["source"], row["destination"], row["account"],
                row["protocol"], row["outcome"]) == (
            original["event_time_us"] // 1_000_000, original["source_host"],
            original["destination_host"], original["user"], original["authentication_type"],
            original["outcome"])
    assert console.get("/api/ops/workspace").json()["summary"]["events"] == 87
