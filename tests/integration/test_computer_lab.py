"""Exercise the locally bundled multi-host demo with the actual TGN."""

import json
import math
from pathlib import Path

import pytest

from scripts.computer_lab import replay

PROJECT = Path(__file__).resolve().parents[2]
BUNDLE = PROJECT / "artifacts/windows-trained-prototype/bundle"


@pytest.mark.parametrize("host_count", [16, 24])
def test_frozen_bundle_replays_all_hosts_past_warmup(tmp_path: Path, host_count: int) -> None:
    data = replay(BUNDLE, tmp_path / "lab.sqlite", host_count)
    original = json.loads((BUNDLE / "bundle.json").read_text(encoding="utf-8"))

    assert len(data["hosts"]) == host_count
    assert data["scored"] == original["warm_up_events"] + host_count * 10
    assert sum(not event["warm_up"] for event in data["events"]) == host_count * 10
    assert {host for event in data["events"] for host in
            (event["source_host"], event["destination_host"])} == set(data["hosts"])
    assert all(math.isfinite(event["anomaly_score"]) for event in data["events"])
    assert [event["processing_sequence"] for event in data["events"]] == list(
        range(1, data["scored"] + 1)
    )
    assert all(
        event["is_alert"] == (event["anomaly_score"] >= original["threshold"])
        for event in data["events"]
    )
