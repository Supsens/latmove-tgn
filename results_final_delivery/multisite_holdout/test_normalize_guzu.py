import csv
import io
from datetime import datetime

import pytest


def fixture():
    text = """timestamp,user,src_ip,action,status,host,event_id
2026-08-07T09:04:49,fictional-user,203.0.113.50,login,success,VPN-GATEWAY,4624
2026-08-07T08:00:12,fictional-user,192.0.2.1,login,failure,WORKSTATION,4625
2026-08-07T09:02:11,fictional-user,203.0.113.50,login,failure,VPN-GATEWAY,4625
2026-08-07T13:38:10,fictional-user,192.0.2.1,logout,success,WORKSTATION,4634
"""
    return list(csv.DictReader(io.StringIO(text)))


def test_success_and_failure_stay_independent_of_publisher_label():
    from normalize_guzu import normalize_rows

    result = normalize_rows(fixture())
    assert [(row["success"], row["label"]) for row in result] == [(False, 0), (False, 1), (True, 1)]


def test_output_preserves_direction_time_and_missing_protocol_fields():
    from normalize_guzu import normalize_rows

    first, second, third = normalize_rows(fixture())
    assert first == {
        "timestamp": datetime(2026, 8, 7, 8, 0, 12),
        "source_host": "192.0.2.1",
        "destination_host": "WORKSTATION",
        "authentication_type": "Unknown",
        "logon_type": "Unknown",
        "success": False,
        "label": 0,
    }
    assert second["timestamp"] < third["timestamp"]


@pytest.mark.parametrize(
    "change",
    [
        {"host": "OTHER-HOST"},
        {"timestamp": "2026-08-07T09:05:49"},
        {"event_id": "4625"},
        {"src_ip": ""},
        {"timestamp": "2026-08-07T09:04:49+00:00"},
    ],
)
def test_invalid_or_unattributed_event_is_not_relabeled_as_benign(change):
    from normalize_guzu import normalize_rows

    rows = fixture()
    rows[0].update(change)
    with pytest.raises(ValueError):
        normalize_rows(rows)


def test_unpinned_source_is_refused_without_writing_artifact(tmp_path):
    from normalize_guzu import build

    source = tmp_path / "not_the_publisher.csv"
    source.write_text("timestamp,user,src_ip,action,status,host,event_id\n", encoding="utf-8")
    output = tmp_path / "holdout.parquet"
    with pytest.raises(ValueError, match="SHA-256"):
        build(source, output)
    assert not output.exists()
