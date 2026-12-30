"""Synthetic checks for coverage and whole-stream proxy metrics."""

import json
from pathlib import Path
import subprocess
import sys

import pyarrow as pa
import pyarrow.parquet as pq


HERE = Path(__file__).resolve().parent


def test_synthetic_population_audit_and_late_alerts(tmp_path):
    auth_base = {
        "time": [1, 2, 3, 1_209_601, 1_209_602, 1_209_603, 1_814_401, 1_814_403, 1_814_403, 2_592_002],
        "source_user": ["a", "a", "b", "b", "b", "d", "a", "b", "b", "c"],
        "dest_user": ["a"] * 10,
        "source_computer": ["c1"] * 10,
        "dest_computer": ["c2"] * 10,
        "auth_type": ["rare", "common", "common", "rare", "common", "rare",
                      "rare", "common", "common", "new"],
        "logon_type": ["Network"] * 10,
        "orientation": ["LogOn"] * 10,
        "result": ["Success"] * 10,
    }
    tables = {
        "auth": auth_base,
        "redteam": {"time": [1_814_401, 1_814_401, 1_814_403, 2_000_001],
                    "user": ["a", "a", "b", "missing"],
                    "source_computer": ["c1"] * 4, "dest_computer": ["c2"] * 4},
        "proc": {"time": [1, 5_000_000]},
        "flows": {"time": [1, 5_000_000]},
        "dns": {"time": [1, 5_000_000]},
    }
    for name, value in tables.items():
        root = tmp_path / "data" / name
        root.mkdir(parents=True)
        pq.write_table(pa.table(value), root / "part-00000.parquet", row_group_size=2)
    invocation = [sys.executable, "-B", str(HERE / "run_lanl_58day.py"),
                  "--root", str(tmp_path / "data"), "--output", str(tmp_path / "result")]
    result = subprocess.run(invocation, capture_output=True, text=True, check=False)
    assert result.returncode == 1, result.stderr
    census = json.loads((tmp_path / "result" / "census.json").read_text())
    assert census["total_parquet_rows"] == 20
    assert census["coverage_passed"] is False
    assert census["redteam"]["duplicate_rows"] == 1
    assert census["redteam"]["post_day_30_rows"] == 0
    assert census["sources"]["auth"]["max_timestamp"] == 2_592_002

    from run_lanl_58day import run_suffix
    result = run_suffix(tmp_path / "data", 500_000)
    assert result["label_matching"]["unique_keys"] == 3
    assert result["label_matching"]["uniquely_matched"] == 1
    assert result["label_matching"]["ambiguous_keys"] == 1
    assert result["label_matching"]["unmatched_keys"] == 1
    assert result["validation"]["alerts"] == 0
    assert result["validation"]["threshold_semantics"] == "strict"
    assert result["test_days_21_to_30"]["events"] == 1
    assert result["test_days_21_to_30"]["published_positives"] == 1
    assert result["test_days_21_to_30"]["average_precision"] == 1.0
    assert result["test_day_30_onward"]["events"] == 1
    assert result["test_day_30_onward"]["alerts"] == 1
    assert result["test_day_30_onward"]["average_precision"] is None
    assert result["test_day_30_onward"]["recall"] is None
    assert result["test_day_30_onward"]["precision"] is None
