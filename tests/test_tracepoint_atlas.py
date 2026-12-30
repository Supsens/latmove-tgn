"""Atlas is optional in older installs and unavailable in private pilot mode."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from scripts import tracepoint

CSP = "default-src 'none'; script-src 'sha256-abc123='"
PAGE = f'<meta http-equiv="Content-Security-Policy" content="{CSP}"><title>Atlas</title>'


def test_optional_atlas_has_distinct_page_policy(tmp_path, monkeypatch):
    path = tmp_path / "viewer.html"
    monkeypatch.setattr(tracepoint, "ATLAS_STUDY", path)
    app = tracepoint.create_app(db_path=tmp_path / "test.sqlite")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert "data-atlas" not in client.get("/").text
        assert client.get("/research/atlas").status_code == 404
        path.write_text("<title>incomplete</title>", encoding="utf8")
        assert client.get("/research/atlas").status_code == 503
        assert "data-atlas" not in client.get("/").text
        path.write_text(PAGE, encoding="utf8")
        home = client.get("/")
        assert 'data-atlas="available"' in home.text
        assert "script-src 'self'" in home.headers["content-security-policy"]
        page = client.get("/research/atlas")
        assert page.status_code == 200 and page.text == PAGE
        assert page.headers["content-security-policy"] == CSP + "; frame-ancestors 'none'"
        assert page.headers["cache-control"] == "no-store"
        assert client.get("/research/atlas/anything").status_code == 404
        assert client.get("/api/ops/workspace").json()["summary"]["alerts"] == 7


def test_atlas_stays_out_of_pilot(tmp_path, monkeypatch):
    path = tmp_path / "viewer.html"
    path.write_text(PAGE, encoding="utf8")
    monkeypatch.setattr(tracepoint, "ATLAS_STUDY", path)
    app = tracepoint.create_app(pilot_dir=tmp_path / "pilot", pilot_consent=True)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 40010)) as client:
        assert "data-atlas" not in client.get("/").text
        assert client.get("/research/atlas").status_code == 404


def test_launcher_destination_on_reopen(tmp_path, monkeypatch):
    path = tmp_path / "viewer.html"
    path.write_text(PAGE, encoding="utf8")
    monkeypatch.setattr(tracepoint, "ATLAS_STUDY", path)
    monkeypatch.setattr(tracepoint, "_existing_instance", lambda *_args, **_kw: True)
    opened = []
    monkeypatch.setattr(tracepoint.webbrowser, "open", opened.append)
    with tracepoint.socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        for flag in (True, False):
            assert asyncio.run(tracepoint.serve(port, tmp_path / "db", True, atlas=flag)) == 0
    base = f"http://127.0.0.1:{port}/"
    assert opened == [base + "research/atlas", base]
    path.unlink()
    with pytest.raises(ValueError, match="missing"):
        asyncio.run(tracepoint.serve(port, tmp_path / "db", False, atlas=True))
