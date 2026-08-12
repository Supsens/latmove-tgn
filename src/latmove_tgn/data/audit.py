"""Fail-closed validation for processed temporal datasets."""

import hashlib
import json
from pathlib import Path
from typing import cast

import numpy as np
import polars as pl

from latmove_tgn.contracts import AuditReport
from latmove_tgn.data.identity import dataset_identity_hash

REQUIRED_COLUMNS = {
    "event_id",
    "timestamp",
    "source_user",
    "source_host",
    "destination_host",
    "authentication_type",
    "logon_type",
    "success",
    "label",
    "split",
}


def _id_hash(ids: list[int]) -> str:
    return hashlib.sha256(",".join(str(value) for value in ids).encode()).hexdigest()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_dataset(output_dir: Path) -> AuditReport:
    """Validate schema, split isolation, fingerprints, labels, and features."""

    errors: list[str] = []
    manifest_path = output_dir / "subset_manifest.json"
    if not manifest_path.exists():
        return AuditReport(False, ("subset_manifest.json is missing",), {}, {})
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return AuditReport(False, ("manifest root must be an object",), {}, {})
    manifest = cast(dict[str, object], raw)
    expected_counts = cast(dict[str, int], manifest["split_counts"])
    expected_benign_counts = cast(dict[str, int], manifest["split_benign_counts"])
    expected_positive_counts = cast(dict[str, int], manifest["split_positive_counts"])
    expected_hashes = cast(dict[str, str], manifest["event_id_hashes"])
    expected_parquet_hashes = cast(dict[str, str], manifest["parquet_hashes"])
    redteam_label_rows = cast(dict[str, int], manifest["redteam_label_rows"])
    redteam_join = cast(dict[str, object], manifest["redteam_join"])
    feature_columns = tuple(cast(list[str], manifest["feature_columns"]))
    split_bounds = cast(dict[str, int], manifest["split"])
    seen_ids: set[int] = set()
    split_counts: dict[str, int] = {}
    label_counts: dict[str, int] = {}

    for split in ("train", "validation", "test"):
        path = output_dir / f"{split}.parquet"
        if not path.exists():
            errors.append(f"{path.name} is missing")
            continue
        if _sha256(path) != expected_parquet_hashes.get(split):
            errors.append(f"{split} Parquet fingerprint mismatch")
        frame = pl.read_parquet(path)
        split_counts[split] = frame.height
        if frame.height != expected_counts.get(split):
            errors.append(
                f"{split} count mismatch: expected {expected_counts.get(split)}, "
                f"found {frame.height}"
            )
        missing = REQUIRED_COLUMNS - set(frame.columns)
        if missing:
            errors.append(f"{split} missing columns: {sorted(missing)}")
            continue
        missing_features = set(feature_columns) - set(frame.columns)
        if missing_features:
            errors.append(f"{split} missing feature columns: {sorted(missing_features)}")
            continue
        ids = [int(value) for value in frame["event_id"].to_list()]
        if len(ids) != len(set(ids)):
            errors.append(f"{split} contains duplicate event_id values")
        overlap = seen_ids.intersection(ids)
        if overlap:
            errors.append(f"{split} overlaps earlier split event IDs")
        seen_ids.update(ids)
        if _id_hash(ids) != expected_hashes.get(split):
            errors.append(f"{split} event ID fingerprint mismatch")
        timestamps = [int(value) for value in frame["timestamp"].to_list()]
        if timestamps != sorted(timestamps):
            errors.append(f"{split} timestamps are not ordered")
        train_end = int(split_bounds["train_end"])
        validation_end = int(split_bounds["validation_end"])
        if split == "train" and any(value >= train_end for value in timestamps):
            errors.append("train contains timestamp outside [0, train_end)")
        if split == "validation" and any(
            value < train_end or value >= validation_end for value in timestamps
        ):
            errors.append("validation contains timestamp outside configured window")
        if split == "test" and any(value < validation_end for value in timestamps):
            errors.append("test contains timestamp before validation_end")
        labels = [int(value) for value in frame["label"].to_list()]
        if any(value not in (0, 1) for value in labels):
            errors.append(f"{split} contains labels outside {{0,1}}")
        label_counts[split] = sum(labels)
        if label_counts[split] != expected_positive_counts.get(split):
            errors.append(f"{split} positive count mismatch")
        if len(labels) - label_counts[split] != expected_benign_counts.get(split):
            errors.append(f"{split} benign count mismatch")
        if split in {"train", "validation"} and label_counts[split]:
            errors.append(f"{split} contains published malicious labels")
        features = frame.select(feature_columns).to_numpy()
        if not np.isfinite(features).all():
            errors.append(f"{split} contains non-finite features")
        if frame["split"].unique().to_list() != [split]:
            errors.append(f"{split} file contains incorrect split values")

    if sum(split_counts.values()) != cast(int, manifest["event_count"]):
        errors.append("manifest event_count does not equal partition total")
    if sum(label_counts.values()) != cast(int, manifest["labelled_event_count"]):
        errors.append("manifest labelled_event_count does not equal partition total")
    raw_label_rows = int(redteam_label_rows["raw"])
    unique_label_keys = int(redteam_label_rows["unique_keys"])
    duplicate_label_rows = int(redteam_label_rows["duplicate_rows"])
    if raw_label_rows != unique_label_keys + duplicate_label_rows:
        errors.append("red-team raw/unique/duplicate label counts are inconsistent")
    matched_unique_keys = int(cast(int | str, redteam_join["matched_unique_keys"]))
    unmatched_unique_keys = int(
        cast(int | str, redteam_join["unmatched_unique_keys"])
    )
    ambiguous_unique_keys = int(
        cast(int | str, redteam_join["ambiguous_unique_keys"])
    )
    if (
        matched_unique_keys + unmatched_unique_keys + ambiguous_unique_keys
        != unique_label_keys
    ):
        errors.append("red-team unique-key reconciliation counts are inconsistent")
    labelled_auth_rows = int(cast(int | str, redteam_join["labelled_auth_rows"]))
    if (
        labelled_auth_rows != matched_unique_keys
        or labelled_auth_rows != sum(label_counts.values())
    ):
        errors.append("red-team labelled authentication row count mismatch")
    if int(cast(int | str, redteam_join["ambiguous_auth_rows"])) < (
        2 * ambiguous_unique_keys
    ):
        errors.append("red-team ambiguous authentication row count is inconsistent")
    if dataset_identity_hash(manifest) != manifest.get("dataset_hash"):
        errors.append("manifest dataset identity mismatch")
    return AuditReport(
        passed=not errors,
        errors=tuple(errors),
        split_counts=split_counts,
        label_counts=label_counts,
    )
