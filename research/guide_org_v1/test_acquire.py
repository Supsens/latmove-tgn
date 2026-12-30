import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

SCRIPT = Path(__file__).with_name("acquire.py")
COLUMNS = [
    "OrgId", "IncidentId", "AlertId", "Timestamp", "DetectorId",
    "Category", "IncidentGrade", "EntityType", "DeviceId", "AccountSid",
]


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "GUIDE_Train.csv"
    # The multi-line field tests CSV records, not physical newline count.
    records = [
        ["0002", "0003", "0004", "2024-06-02T00:00:00Z", "9", "A", "", "Device", "8", "7"],
        ["0001", "0005", "0006", "2024-06-01T00:00:00Z", "9", "B\nC", "Other", "User", "2", "1"],
        [
            "0000", "0000", "0000", "2024-05-01T00:00:00Z", "9", "A", "TruePositive",
            "Device", "3", "4",
        ],
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Id", *COLUMNS, "Discard"])
        for index, record in enumerate(records):
            writer.writerow([index, *record, "unused"])
    return path


def run_converter(source, output, rows):
    return subprocess.run(
        [
            sys.executable, str(SCRIPT), "--input", str(source), "--out-dir", str(output),
            "--rows", str(rows),
        ],
        capture_output=True, text=True, check=False,
    )


def test_keeps_the_first_records_in_publisher_column_order_with_no_label_filter(source, tmp_path):
    output = tmp_path / "artifacts"
    result = run_converter(source, output, 2)
    assert result.returncode == 0, result.stderr
    table = pq.read_table(output / "input.parquet")
    assert table.column_names == COLUMNS
    assert all(field.type == pa.string() for field in table.schema)
    assert table["OrgId"].to_pylist() == ["0002", "0001"]
    assert table["Category"].to_pylist() == ["A", "B\nC"]
    assert table["IncidentGrade"].to_pylist() == ["", "Other"]
    metadata = json.loads((output / "source.json").read_text(encoding="utf-8"))
    assert metadata["row_count"] == 2
    assert metadata["last_row_ordinal"] == 2
    prefix = source.read_bytes().split(b"2,0000", 1)[0]
    assert metadata["csv_prefix_sha256"] == hashlib.sha256(prefix).hexdigest()
    assert metadata["csv_prefix_bytes"] == len(prefix)
    assert metadata["parquet_sha256"] == hashlib.sha256(
        (output / "input.parquet").read_bytes()
    ).hexdigest()


def test_short_input_does_not_publish_partial_sample(source, tmp_path):
    output = tmp_path / "artifacts"
    result = run_converter(source, output, 4)
    assert result.returncode != 0
    assert "expected 4 data rows; received 3" in result.stderr
    assert not (output / "input.parquet").exists()
    assert not (output / "source.json").exists()


def test_refuses_to_replace_existing_output(source, tmp_path):
    output = tmp_path / "artifacts"
    output.mkdir()
    existing = output / "input.parquet"
    existing.write_bytes(b"keep me")
    result = run_converter(source, output, 2)
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert existing.read_bytes() == b"keep me"
