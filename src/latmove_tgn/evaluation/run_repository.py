"""Immutable run artifact validation and lookup."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import polars as pl

REQUIRED_FILES = {
    "config.yaml",
    "manifest.json",
    "environment.json",
    "validation_scores.parquet",
    "scores.parquet",
    "alerts.parquet",
    "paths.json",
    "event_metrics.json",
    "path_metrics.json",
    "timing.json",
    "memory.json",
    "validation.json",
}


@dataclass(frozen=True, slots=True)
class RunValidationReport:
    passed: bool
    errors: tuple[str, ...]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_run(run_dir: Path) -> RunValidationReport:
    """Validate completeness, hashes, alerts, and path references."""

    errors = []
    missing = sorted(name for name in REQUIRED_FILES if not (run_dir / name).exists())
    if missing:
        errors.append(f"missing run files: {missing}")
    checkpoint = run_dir / "checkpoint"
    if not checkpoint.is_dir() or not any(checkpoint.iterdir()):
        errors.append("checkpoint directory is missing or empty")
    validation_path = run_dir / "validation.json"
    if validation_path.exists():
        raw = json.loads(validation_path.read_text(encoding="utf-8"))
        expected = cast(dict[str, str], raw.get("artifact_hashes", {}))
        for relative, digest in expected.items():
            path = run_dir / relative
            if not path.exists():
                errors.append(f"hashed artifact is missing: {relative}")
            elif _sha256(path) != digest:
                errors.append(f"artifact hash mismatch: {relative}")
    if (run_dir / "scores.parquet").exists() and (run_dir / "alerts.parquet").exists():
        scores = pl.read_parquet(run_dir / "scores.parquet")
        alerts = pl.read_parquet(run_dir / "alerts.parquet")
        expected_alert_ids = scores.filter(pl.col("is_alert"))["event_id"].cast(
            pl.String
        ).to_list()
        actual_alert_ids = alerts["event_id"].cast(pl.String).to_list()
        if actual_alert_ids != expected_alert_ids:
            errors.append("alerts do not match thresholded scores")
        if not scores["anomaly_score"].is_between(0.0, 1.0, closed="both").all():
            errors.append("scores are outside [0, 1]")
    if (run_dir / "paths.json").exists() and (run_dir / "alerts.parquet").exists():
        paths = json.loads((run_dir / "paths.json").read_text(encoding="utf-8"))
        alert_ids = set(
            pl.read_parquet(run_dir / "alerts.parquet")["event_id"]
            .cast(pl.String)
            .to_list()
        )
        for path in paths:
            if not set(path["event_ids"]) <= alert_ids:
                errors.append(f"path {path['path_id']} references non-alert events")
    return RunValidationReport(not errors, tuple(errors))
