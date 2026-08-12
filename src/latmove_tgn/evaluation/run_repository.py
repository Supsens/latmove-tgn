"""Immutable run artifact validation and lookup."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

import numpy as np
import polars as pl

from latmove_tgn.contracts import AlertThresholdRule
from latmove_tgn.data.reconciliation import RedTeamReconciliation
from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)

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

RULE_COLUMNS = {
    "threshold": "threshold",
    "threshold_semantics": "threshold_semantics",
    "configured_alert_budget_per_million": "configured_budget_per_million",
    "validation_event_count": "validation_event_count",
    "target_validation_alert_count": "target_alert_count",
    "achieved_validation_alert_count": "achieved_alert_count",
    "achieved_validation_alerts_per_million": (
        "achieved_validation_alerts_per_million"
    ),
}

ALERT_COLUMNS = [
    "event_id",
    "timestamp",
    "source",
    "destination",
    "anomaly_score",
    "configured_alert_budget_per_million",
    "validation_event_count",
    "target_validation_alert_count",
    "achieved_validation_alert_count",
    "achieved_validation_alerts_per_million",
    "threshold",
    "threshold_semantics",
    "model_name",
    "model_version",
    "run_id",
]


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


def _int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"{name} must be an integer")
    return int(value)


def _float(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{name} must be numeric")
    return float(value)


def _threshold_rule(manifest: dict[str, object]) -> AlertThresholdRule:
    semantics = str(manifest["threshold_semantics"])
    if semantics not in {"inclusive", "strict"}:
        raise ValueError("threshold semantics are invalid")
    return AlertThresholdRule(
        configured_budget_per_million=_int(
            manifest["configured_alert_budget_per_million"],
            "configured_alert_budget_per_million",
        ),
        validation_event_count=_int(
            manifest["validation_event_count"], "validation_event_count"
        ),
        target_alert_count=_int(
            manifest["target_validation_alert_count"],
            "target_validation_alert_count",
        ),
        achieved_alert_count=_int(
            manifest["achieved_validation_alert_count"],
            "achieved_validation_alert_count",
        ),
        achieved_validation_alerts_per_million=_float(
            manifest["achieved_validation_alerts_per_million"],
            "achieved_validation_alerts_per_million",
        ),
        threshold=_float(manifest["threshold"], "threshold"),
        threshold_semantics=cast(Literal["inclusive", "strict"], semantics),
    )


def _validate_rule_columns(
    frame: pl.DataFrame,
    artifact_name: str,
    rule: AlertThresholdRule,
) -> list[str]:
    errors = []
    for column, attribute in RULE_COLUMNS.items():
        if column not in frame.columns:
            errors.append(
                f"{artifact_name} threshold rule column is missing: {column}"
            )
            continue
        expected = getattr(rule, attribute)
        if any(value != expected for value in frame[column].to_list()):
            errors.append(
                f"{artifact_name} threshold rule column differs from manifest: "
                f"{column}"
            )
    return errors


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
        try:
            raw = json.loads(validation_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            errors.append("validation.json is not valid JSON")
            raw = None
        raw_hashes = raw.get("artifact_hashes") if isinstance(raw, dict) else None
        if not isinstance(raw_hashes, dict) or any(
            not isinstance(relative, str) or not isinstance(digest, str)
            for relative, digest in raw_hashes.items()
        ):
            errors.append("validation artifact_hashes must be a string map")
        else:
            expected = cast(dict[str, str], raw_hashes)
            actual = {
                path.relative_to(run_dir).as_posix()
                for path in run_dir.rglob("*")
                if path.is_file() and path != validation_path
            }
            expected_names = set(expected)
            missing_hashes = sorted(actual - expected_names)
            extra_hashes = sorted(expected_names - actual)
            if missing_hashes:
                errors.append(f"unhashed run artifacts: {missing_hashes}")
            if extra_hashes:
                errors.append(
                    f"hash entries without run artifacts: {extra_hashes}"
                )
            for relative in sorted(expected_names & actual):
                digest = expected[relative]
                if len(digest) != 64 or any(
                    character not in "0123456789abcdefABCDEF"
                    for character in digest
                ):
                    errors.append(
                        f"artifact hash entry is empty or invalid: {relative}"
                    )
                elif _sha256(run_dir / relative) != digest.lower():
                    errors.append(f"artifact hash mismatch: {relative}")
    rule: AlertThresholdRule | None = None
    manifest: dict[str, object] | None = None
    reconciliation: RedTeamReconciliation | None = None
    manifest_path = run_dir / "manifest.json"
    if manifest_path.exists():
        try:
            raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(raw_manifest, dict):
                raise TypeError("manifest root must be an object")
            manifest = cast(dict[str, object], raw_manifest)
            rule = _threshold_rule(manifest)
            if _int(manifest["alert_budget_per_million"], "alert_budget_per_million") != (
                rule.configured_budget_per_million
            ):
                errors.append("configured alert budget aliases disagree")
        except (KeyError, TypeError, ValueError):
            errors.append("manifest threshold rule is missing or invalid")
        if manifest is None:
            errors.append("red-team reconciliation is invalid")
        else:
            try:
                reconciliation = RedTeamReconciliation.from_payloads(
                    manifest.get("redteam_label_rows"),
                    manifest.get("redteam_join"),
                    manifest.get("labelled_event_count"),
                )
            except (KeyError, TypeError, ValueError):
                errors.append("red-team reconciliation is invalid")
    validation_scores_path = run_dir / "validation_scores.parquet"
    if rule is not None and validation_scores_path.exists():
        validation_scores = pl.read_parquet(validation_scores_path)[
            "anomaly_score"
        ].to_numpy().astype(np.float64)
        selected_rule = select_threshold_for_alert_budget(
            validation_scores,
            rule.configured_budget_per_million,
        )
        if selected_rule != rule:
            errors.append("manifest threshold rule does not match validation scores")
    if (run_dir / "scores.parquet").exists() and (run_dir / "alerts.parquet").exists():
        scores = pl.read_parquet(run_dir / "scores.parquet")
        alerts = pl.read_parquet(run_dir / "alerts.parquet")
        if "label" not in scores.columns:
            errors.append("scores.parquet label column is missing")
        elif reconciliation is not None and int(scores["label"].sum()) != (
            reconciliation.labelled_auth_rows
        ):
            errors.append(
                "red-team labelled event count differs from scores.parquet"
            )
        if rule is not None:
            errors.extend(_validate_rule_columns(scores, "scores.parquet", rule))
            errors.extend(_validate_rule_columns(alerts, "alerts.parquet", rule))
            expected_decisions = apply_alert_threshold(
                scores["anomaly_score"].to_numpy().astype(np.float64),
                rule,
            )
            actual_decisions = scores["is_alert"].to_numpy().astype(np.bool_)
            if not np.array_equal(expected_decisions, actual_decisions):
                errors.append(
                    "score alert decisions do not match recorded threshold rule"
                )
        expected_alert_ids = scores.filter(pl.col("is_alert"))["event_id"].cast(
            pl.String
        ).to_list()
        actual_alert_ids = alerts["event_id"].cast(pl.String).to_list()
        if actual_alert_ids != expected_alert_ids:
            errors.append("alerts do not match thresholded scores")
        if alerts.columns != ALERT_COLUMNS:
            errors.append("alerts do not have the expected filtered score columns")
        elif all(column in scores.columns for column in ALERT_COLUMNS):
            expected_alerts = scores.filter(pl.col("is_alert")).select(ALERT_COLUMNS)
            if not alerts.equals(expected_alerts):
                errors.append("alerts are not an exact filtered copy of scores")
        else:
            errors.append("scores do not have the expected alert projection columns")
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
