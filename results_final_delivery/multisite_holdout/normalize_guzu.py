"""Normalize a pinned, static authentication teaching fixture; no live access."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import datetime
from ipaddress import ip_address
from pathlib import Path
from typing import TypedDict

import pyarrow as pa
import pyarrow.parquet as pq

SOURCE_SHA256 = "417c21578487e50cfb75b6d69d63f635ebb4ea96253fa83ed49683850c366b26"
SOURCE_COLUMNS = ("timestamp", "user", "src_ip", "action", "status", "host", "event_id")
CAMPAIGN_HOST = "VPN-GATEWAY"
CAMPAIGN_ADDRESS = "203.0.113.50"  # Publisher's fictional, documentation-range origin.
CAMPAIGN_FIRST_FAILURE = datetime(2026, 8, 7, 9, 2, 11)
CAMPAIGN_LAST_FAILURE = datetime(2026, 8, 7, 9, 4, 35)
CAMPAIGN_SUCCESS = datetime(2026, 8, 7, 9, 4, 49)
EVENT_IDS = {
    ("login", "success"): "4624",
    ("login", "failure"): "4625",
    ("logout", "success"): "4634",
}
SCHEMA = pa.schema(
    [
        pa.field("timestamp", pa.timestamp("us"), nullable=False),
        pa.field("source_host", pa.string(), nullable=False),
        pa.field("destination_host", pa.string(), nullable=False),
        pa.field("authentication_type", pa.string(), nullable=False),
        pa.field("logon_type", pa.string(), nullable=False),
        pa.field("success", pa.bool_(), nullable=False),
        pa.field("label", pa.int8(), nullable=False),
    ]
)


class AuthRow(TypedDict):
    timestamp: datetime
    source_host: str
    destination_host: str
    authentication_type: str
    logon_type: str
    success: bool
    label: int


def normalize_rows(rows: Iterable[Mapping[str, str]]) -> list[AuthRow]:
    """Validate one event at a time and retain only authentication attempts."""
    normalized: list[AuthRow] = []
    for line, row in enumerate(rows, 2):
        action = row["action"]
        status = row["status"]
        if EVENT_IDS.get((action, status)) != row["event_id"]:
            raise ValueError(f"inconsistent action, outcome or event ID at CSV record {line}")
        if action == "logout":
            continue
        try:
            timestamp = datetime.strptime(row["timestamp"], "%Y-%m-%dT%H:%M:%S")
            source = str(ip_address(row["src_ip"]))
        except ValueError:
            raise ValueError(f"invalid timestamp or origin at CSV record {line}") from None
        destination = row["host"].strip()
        if not destination or source.casefold() == destination.casefold():
            raise ValueError(f"missing or non-directed destination at CSV record {line}")
        success = status == "success"
        is_campaign = source == CAMPAIGN_ADDRESS
        if is_campaign:
            matched_time = (
                timestamp == CAMPAIGN_SUCCESS
                if success
                else CAMPAIGN_FIRST_FAILURE <= timestamp <= CAMPAIGN_LAST_FAILURE
            )
            if destination != CAMPAIGN_HOST or not matched_time:
                raise ValueError(
                    f"campaign origin outside documented incident at CSV record {line}"
                )
        normalized.append(
            {
                "timestamp": timestamp,
                "source_host": source,
                "destination_host": destination,
                "authentication_type": "Unknown",
                "logon_type": "Unknown",
                "success": success,
                "label": int(is_campaign),
            }
        )
    return sorted(normalized, key=lambda row: row["timestamp"])


def build(input_csv: Path, output_parquet: Path) -> None:
    payload = input_csv.read_bytes()
    if hashlib.sha256(payload).hexdigest() != SOURCE_SHA256:
        raise ValueError("source CSV does not match its pinned SHA-256")
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), strict=True)
    if tuple(reader.fieldnames or ()) != SOURCE_COLUMNS:
        raise ValueError("unexpected CSV header")
    rows = list(reader)
    normalized = normalize_rows(rows)
    if len(rows) != 40 or Counter((row["label"], row["success"]) for row in normalized) != {
        (0, False): 7,
        (0, True): 11,
        (1, False): 12,
        (1, True): 1,
    }:
        raise ValueError("fixture row counts do not match documented scenario and audited input")
    pq.write_table(pa.Table.from_pylist(normalized, schema=SCHEMA), output_parquet)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", type=Path)
    parser.add_argument("output_parquet", type=Path)
    args = parser.parse_args()
    build(args.input_csv, args.output_parquet)
