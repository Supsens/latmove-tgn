import hashlib
import io
import json
import zipfile

import pytest

from . import workload as w


def document(second=2, code="4624", **overrides):
    return {"_source": {
        "event_id": code, "source_name": "Microsoft-Windows-Security-Auditing",
        "event_original_time": f"2022-07-01T00:00:{second:02d}.125Z",
        "host_name": "DeskTwo", "WorkstationName": "DeskOne",
        "LogonType": "3", "AuthenticationPackageName": "Kerberos", **overrides,
    }}


def as_jsonl(*rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


def test_missing_and_local_hosts_not_inferred_from_accounts_or_ips():
    rows = as_jsonl(document(1, "42"), document(3, WorkstationName="-",
                    TargetUserName="account-not-host", IpAddress="192.0.2.5"),
                    document(3, WorkstationName="DESKTWO."),
                    document(3, host_name="-"), document(4, "42"))
    events, audit = w.map_prefix(rows)
    assert not events
    assert audit["exclusions"]["missing_workstation_name"] == 1
    assert audit["exclusions"]["self_logon"] == 1
    assert audit["exclusions"]["missing_destination_host"] == 1


def test_boundary_groups_and_audit_counts_apply_even_when_out_of_order():
    raw = as_jsonl(document(4), document(3, "4625"), document(4), document(2), document(5))
    rows, audit = w.map_prefix(raw + b'{"partial":"unterminated')
    assert [r["timestamp"] for r in rows] == [1656633602, 1656633603]
    assert [r["success"] for r in rows] == [True, False]
    assert [(r["authentication_type"], r["logon_type"]) for r in rows] == [
        ("Kerberos", "Network"), ("Kerberos", "Network")]
    assert audit["out_of_order_second_transitions"] == 2
    assert audit["exclusions"]["boundary_second"] == 3
    assert audit["complete_records"] == 5
    assert audit["incomplete_tail_bytes"] > 0
    assert "desk" not in json.dumps(rows).casefold()
    assert rows[0]["source_host"] == rows[1]["source_host"]
    assert rows[0]["destination_host"] != rows[0]["source_host"]


def test_counterfeit_provider_and_no_timezone_are_rejected():
    rows, audit = w.map_prefix(as_jsonl(document(1), document(2, source_name="other"),
        document(3, event_original_time="2022-07-01T03:00:04"), document(5)))
    assert not rows
    assert audit["exclusions"]["other_provider"] == 1
    assert audit["exclusions"]["missing_or_invalid_time"] == 1


def test_archive_member_check_deflate_cap_and_prefix_hash():
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(w.MEMBER, b"x" * 10000)
    b = f.getvalue()
    assert w.inflate_member(b, 27) == b"x" * 27
    with pytest.raises(ValueError, match="member"):
        w.inflate_member(b.replace(w.MEMBER.encode(), b"x" * len(w.MEMBER)), 27)
    with pytest.raises(ValueError, match="hash"):
        w.check_sha(b, "0" * 64)
    assert w.check_sha(b, hashlib.sha256(b).hexdigest()) == hashlib.sha256(b).hexdigest()


def test_workload_denominators_do_not_invent_labels_or_complete_time_window():
    from . import score
    rows = [
        {"source_host":"h1","destination_host":"h2","timestamp":1,"success":True},
        {"source_host":"h1","destination_host":"h3","timestamp":2,"success":False},
        {"source_host":"h1","destination_host":"h2","timestamp":2,"success":True}]
    report = score.describe_flags(rows, [True, False, True])
    assert report["admitted_edges"] == 3 and report["unique_hosts"] == 3
    assert report["unique_directed_pairs"] == 2 and report["flagged_edges"] == 2
    assert report["unique_flagged_directed_pairs"] == 1
    assert report["flags_per_1000_admitted_events"] == pytest.approx(2000 / 3)
    assert "false_positive_rate" not in report and "alerts_per_day" not in report
    with pytest.raises(ValueError):
        score.describe_flags([], [])
    with pytest.raises(ValueError):
        score.describe_flags(rows, [True])
