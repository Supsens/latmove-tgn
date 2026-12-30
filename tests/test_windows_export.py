import json

import pytest
from fastapi.testclient import TestClient

from scripts.tracepoint import create_app
from scripts.windows_export import alias_key, normalize


def event(i=1, kind=4625, source="WORKSTATION-LITERAL", other="PRIVATEVALUE"):
    return f"""<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System>
    <Provider Name="Microsoft-Windows-Security-Auditing"/><EventID>{kind}</EventID>
    <TimeCreated SystemTime="2026-01-15T08:21:13.9999999Z"/><EventRecordID>{i}</EventRecordID>
    <Channel>Security</Channel><Computer>SERVER-LITERAL</Computer></System><EventData>
    <Data Name="WorkstationName">{source}</Data><Data Name="TargetUserName">ACCOUNT-LITERAL</Data>
    <Data Name="TargetDomainName">DOMAIN-LITERAL</Data>
    <Data Name="AuthenticationPackageName">Kerberos</Data>
    <Data Name="LogonType">3</Data><Data Name="IgnoredField">{other}</Data></EventData></Event>"""


def test_pseudonyms_stable_chronology_ties_kept_private(tmp_path):
    data = (
        "<Events>" + event(2) + event(1, 4624) + event(8, 4768) + event(4, source="-") + "</Events>"
    ).encode("utf-16")
    key = alias_key(tmp_path / "ops.sqlite")
    out = normalize(data, key)
    assert out["skipped"] == {"unsupported": 1, "incomplete": 1}
    assert {r["outcome"] for r in out["events"]} == {"success", "failure"}
    assert {r["timestamp"] for r in out["events"]} == {1768465273}
    assert len({r["event_id"] for r in out["events"]}) == 2
    assert "LITERAL" not in json.dumps(out) and "PRIVATEVALUE" not in json.dumps(out)
    assert normalize(data, alias_key(tmp_path / "ops.sqlite")) == out
    assert normalize(data, alias_key(tmp_path / "other.sqlite")) != out


def test_rejects_unsupported_documents_and_oversized_input():
    for data in (b"<!DOCTYPE bad><Event/>", b"<Event/>", b"<br/>", b"bad", b"x" * 1048577):
        with pytest.raises(ValueError):
            normalize(data, bytes(32))


def test_xml_record_id_uses_canonical_utc_at_windows_tick_precision():
    def ident(stamp):
        raw = event().replace("2026-01-15T08:21:13.9999999Z", stamp).encode()
        return normalize(raw, bytes(32))["events"][0]["event_id"]

    reference = ident("2026-01-15T08:21:13.100Z")
    assert reference == ident("2026-01-15T08:21:13.1+00:00")
    assert reference == ident("2026-01-15T13:51:13.1000000+05:30")
    assert reference != ident("2026-01-15T08:21:13.1000001Z")


def test_ip_only_sources_canonicalized_or_skipped():
    def ip_event(idx, addr):
        return event(idx, 4624 if idx % 2 else 4625, "-").replace(
            '<Data Name="LogonType">',
            f'<Data Name="IpAddress">{addr}</Data><Data Name="LogonType">',
        )

    raw = (
        "<Events>"
        + "".join(
            ip_event(i, a)
            for i, a in enumerate(
                [
                    "2001:db8::1",
                    "2001:0db8:0:0:0:0:0:1",
                    "0:0:0:0:0:0:0:1",
                    "0.0.0.0",
                    "::",
                    "not-an-address",
                    "::ffff:127.0.0.5",
                ],
                1,
            )
        )
        + "</Events>"
    )
    out = normalize(raw.encode(), bytes(32))
    a, b, c, d = out["events"]
    assert out["skipped"]["incomplete"] == 3
    assert a["source"] == b["source"] and a["outcome"] != b["outcome"]
    assert c["source"] == c["destination"] == d["source"]


def test_same_origin_preview_then_import_and_retry(tmp_path):
    app = create_app(db_path=tmp_path / "ops.sqlite")
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 5000)) as api:
        xml = ("<Events>" + "".join(event(i) for i in range(1, 4)) + "</Events>").encode()
        before = api.get("/api/ops/workspace").json()["summary"]
        url = "/api/ops/windows-preview"
        assert api.post(url, content=xml).status_code == 403
        hdr = {"Origin": "http://127.0.0.1", "Content-Type": "application/xml"}
        assert api.post(url, headers=hdr, content=b"<bad/>").status_code == 422
        assert api.post(url, headers=hdr, content=b"x" * 1048577).status_code == 413
        preview = api.post(url, headers=hdr, content=xml)
        assert preview.status_code == 200
        assert before == api.get("/api/ops/workspace").json()["summary"]
        group = {"events": preview.json()["events"]}
        hdr.pop("Content-Type")
        reply = api.post("/api/ops/ingest/batch", headers=hdr, json=group).json()["results"]
        assert sum(len(r["alert_ids"]) for r in reply) == 1
        assert all(
            r["duplicate"]
            for r in api.post("/api/ops/ingest/batch", headers=hdr, json=group).json()["results"]
        )
        overlap = ("<Events>" + event(2) + event(4) + "</Events>").encode()
        more = api.post(url, headers={**hdr, "Content-Type": "application/xml"}, content=overlap)
        mixed = api.post(
            "/api/ops/ingest/batch", headers=hdr, json={"events": more.json()["events"]}
        ).json()["results"]
        assert mixed[0]["duplicate"]
        assert mixed[1]["status"] == "quarantined" and not mixed[1]["visible_in_workspace"]
