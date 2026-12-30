"""Offline coverage of journal reconciliation, including rehashed tampering."""
import hashlib
import json

import pytest

from scripts.observed_auth_capture import FILES, ROUTES, verify


def fixture(directory):
    source, relay, destination = ROUTES[0]
    events, receipts = [], []
    for i, (src, dst) in enumerate(((source, relay), (relay, destination))):
        fields = dict(block_id=0, event_id=str(i), source_host=src, destination_host=dst, principal="employee-0")
        events.append(dict(**fields, timestamp_ns=10 + i * 10, outcome="success", authentication_type="HMAC-SHA256"))
        receipts.append(dict(**fields, request_id=str(i), transaction_id="t", ordinal=i, operation="business",
                             started_ns=8 + i * 10, completed_ns=30 - i, status=200))
    for name, rows in zip(FILES, (events, receipts[::-1])):
        (directory / name).write_text("".join(json.dumps(row) + "\n" for row in rows))
    (directory / FILES[2]).write_text(json.dumps({"routes": ROUTES, "blocks": [dict(block_id=0, start_ns=0, end_ns=40, workflows=1, singles=0)]}))
    seal(directory)


def seal(directory):
    (directory / "manifest.json").write_text(json.dumps({"sha256": {
        key: hashlib.sha256((directory / key).read_bytes()).hexdigest() for key in FILES
    }}))


def test_receipt_join_accepts_out_of_order_completions(tmp_path):
    fixture(tmp_path)
    assert verify(tmp_path) == [{"block_id": 0, "first_event_id": "0", "second_event_id": "1"}]


@pytest.mark.parametrize("field,value", [("event_id", "missing"), ("ordinal", 0), ("principal", "wrong"),
                                         ("started_ns", 5), ("completed_ns", 31)])
def test_reconciliation_rejects_disagreement(tmp_path, field, value):
    fixture(tmp_path)
    path = tmp_path / FILES[1]
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0][field] = value
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    seal(tmp_path)
    with pytest.raises(ValueError):
        verify(tmp_path)


def test_rehashed_route_substitution_fails(tmp_path):
    fixture(tmp_path)
    path = tmp_path / "metadata.json"
    metadata = json.loads(path.read_text())
    metadata["pace"] = "confirm"
    path.write_text(json.dumps(metadata))
    seal(tmp_path)
    with pytest.raises(ValueError, match="route configuration"):
        verify(tmp_path)
