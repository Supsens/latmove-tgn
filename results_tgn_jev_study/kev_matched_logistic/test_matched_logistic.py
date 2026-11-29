"""Check matched provenance, reproducibility, and the full-stream score contract."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KEYS = ["event_id", "timestamp", "label"]


def test_original_fit_scores_full_frozen_split(tmp_path):
    output = tmp_path / "result"
    invocation = [sys.executable, "-B", str(HERE / "run_matched_logistic.py"), "--output", str(output)]
    run = subprocess.run(invocation, cwd=ROOT, capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr

    receipt = json.loads((output / "summary.json").read_text())
    assert receipt["sample_sizes"] == {
        "pilot_training_events": 256, "pilot_training_positives": 128,
        "pilot_validation_events": 104, "pilot_validation_positives": 52,
        "validation_events": 100_052, "validation_positives": 52,
        "test_events": 250_050, "test_positives": 50,
    }
    assert receipt["original_pilot_validation"]["max_absolute_score_delta"] <= 1e-10
    assert abs(receipt["original_pilot_validation"]["average_precision"] - 0.9655520105355557) < 1e-12

    validation = pl.read_parquet(output / "validation_predictions.parquet")
    test = pl.read_parquet(output / "test_predictions.parquet")
    fixed = pl.read_parquet(HERE.parent / "xgb_tgn_fixed" / "test_predictions.parquet")
    assert test.columns == [*KEYS, "logistic_matched_score"]
    assert test.select(KEYS).equals(fixed.select(KEYS))
    assert np.isfinite(test["logistic_matched_score"].to_numpy()).all()
    published = receipt["result"]
    op = np.greater_equal if published["threshold_semantics"] == "inclusive" else np.greater
    assert op(validation["logistic_matched_score"].to_numpy(), published["threshold"]).sum() == 100
    alerts = op(test["logistic_matched_score"].to_numpy(), published["threshold"])
    gold = test["label"].to_numpy() == 1
    assert published["true_alerts"] == np.count_nonzero(alerts & gold)
    assert published["false_alerts"] == np.count_nonzero(alerts & ~gold)
    assert published["average_precision"] == average_precision_score(gold, test["logistic_matched_score"].to_numpy())
    for audit_line in (output / "SHA256SUMS").read_text().splitlines():
        digest, name = audit_line.split("  ")
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest
    duplicate = subprocess.run(invocation, cwd=ROOT, capture_output=True, text=True, check=False)
    assert duplicate.returncode != 0
    assert "Preserve existing outputs" in duplicate.stderr
