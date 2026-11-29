"""Admission rules for the public PicoDomain replay (no network or target labels)."""
from importlib.util import find_spec


def adapter():
    assert find_spec("scripts.blind_pico_adapter"), "The passive PicoDomain adapter is missing"
    from scripts import blind_pico_adapter
    return blind_pico_adapter


def record(**updates):
    return {"ts": "2019-07-20T09:00:25.900000Z", "uid": "abc", "id.orig_h": "10.99.99.21",
            "id.resp_h": "10.99.99.22", "id.resp_p": 445, **updates}


def test_admit_only_direct_auth_with_explicit_boolean_outcome():
    a = adapter()
    assert a.as_auth("ntlm", record()) is None
    assert a.as_auth("ntlm", record(success="false")) is None
    assert a.as_auth("kerberos", record(success=True, request_type="TGS")) is None
    assert a.as_auth("kerberos", record(success=True, request_type="AS")) is None
    assert a.as_auth("kerberos", record(success=True, request_type="AP", **{"id.resp_p":88})) is None
    row = a.as_auth("kerberos", record(success=False, request_type="AP"))
    assert (row["success"], row["authentication_type"]) == (False, "Kerberos")
    row = a.as_auth("ntlm", record(success=True))
    assert (row["source_host"], row["destination_host"], row["authentication_type"]) == (
        "10.99.99.21", "10.99.99.22", "NTLM"
    )


def test_transport_keeps_all_internal_ports_but_rejects_incomplete_or_offsite_flows():
    a = adapter()
    r = record(conn_state="SF", proto="tcp", **{"id.resp_p": 55555}, duration=9.9)
    assert a.as_transport(r)["timestamp"] == 1563613236  # ceil(start + 9.9s), not prior to closure
    assert a.as_transport({**r, "duration": -1}) is None
    assert a.as_transport({**r, "duration": float("nan")}) is None
    assert a.as_transport({**r, "duration": None}) is None
    assert a.as_transport(r)["authentication_type"] == "TCP connection"
    assert a.as_transport(r)["logon_type"] == "Unknown"
    assert a.as_transport({**r, "proto":"udp"}) is None
    assert a.as_transport({**r, "conn_state":"S0"}) is None
    assert a.as_transport({**r, "id.resp_h":"203.0.113.4"}) is None
    assert a.as_transport({**r, "id.resp_h":"10.99.99.21"}) is None
    assert a.as_transport({**r, "id.orig_h":"10.99.99.255"}) is None


def test_truth_preserves_utc_manual_accuracy_and_links_consecutive_pivots():
    a = adapter()
    path, = a.references()
    assert [h["source_host"] for h in path["hops"]] == [
        "10.99.99.152", "10.99.99.30", "10.99.99.29"]
    assert [h["destination_host"] for h in path["hops"]] == [
        "10.99.99.30", "10.99.99.29", "10.99.99.27"]
    import datetime
    first = path["hops"][0]
    assert datetime.datetime.fromtimestamp(first["start"], datetime.timezone.utc).isoformat() == "2019-07-20T15:06:24+00:00"
    assert datetime.datetime.fromtimestamp(first["end"], datetime.timezone.utc).isoformat() == "2019-07-20T15:08:47+00:00"
