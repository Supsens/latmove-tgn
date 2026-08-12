"""Streaming LANL subset preprocessing into reproducible Parquet."""

import hashlib
import json
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import cast

import numpy as np
import polars as pl

from latmove_tgn.config import AppConfig
from latmove_tgn.contracts import DatasetManifest, EventBatch
from latmove_tgn.data.identity import dataset_identity_hash
from latmove_tgn.data.labels import event_key
from latmove_tgn.data.lanl_parser import iter_auth_events, read_redteam_key_report
from latmove_tgn.data.splits import SplitName, assign_split, group_atomic_batches
from latmove_tgn.features.causal_features import (
    FEATURE_NAMES,
    CausalFeatureState,
    FeatureVocabulary,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _id_hash(ids: list[int]) -> str:
    payload = ",".join(str(event_id) for event_id in ids).encode()
    return hashlib.sha256(payload).hexdigest()


def _fit_training_vocabulary(
    config: AppConfig,
    progress: Callable[[str], None] | None,
) -> FeatureVocabulary:
    authentication_types: set[str] = set()
    logon_types: set[str] = set()
    next_report = 5_000_000
    for event in iter_auth_events(config.dataset.auth_path):
        if event.timestamp >= config.split.train_end:
            break
        authentication_types.add(event.authentication_type)
        logon_types.add(event.logon_type)
        if progress is not None and event.event_id >= next_report:
            progress(f"Vocabulary scan: {event.event_id:,} logon events")
            next_report += 5_000_000
    if not authentication_types or not logon_types:
        raise ValueError("training split contains no authentication events")
    return FeatureVocabulary(
        {value: index for index, value in enumerate(sorted(authentication_types), 1)},
        {value: index for index, value in enumerate(sorted(logon_types), 1)},
    )


def _select(
    split: SplitName,
    event_id: int,
    label: int,
    selected_benign_count: int,
    config: AppConfig,
) -> bool:
    limits = {
        "train": config.subset.max_train_events,
        "validation": config.subset.max_validation_events,
        "test": config.subset.max_test_events,
    }
    if label:
        return True
    if selected_benign_count >= limits[split]:
        return False
    return event_id % config.subset.benign_stride == 0


def preprocess_lanl(
    config: AppConfig,
    progress: Callable[[str], None] | None = None,
) -> DatasetManifest:
    """Create deterministic, leakage-safe Parquet partitions."""

    redteam_report = read_redteam_key_report(config.dataset.redteam_path)
    redteam_keys = set(redteam_report.keys)
    if not redteam_keys:
        raise ValueError("red-team file contains no events")
    vocabulary = _fit_training_vocabulary(config, progress)
    feature_state = CausalFeatureState(vocabulary)
    feature_columns = tuple(f"feature_{name}" for name in FEATURE_NAMES)
    rows: dict[SplitName, list[dict[str, object]]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    benign_counts: dict[SplitName, int] = {
        "train": 0,
        "validation": 0,
        "test": 0,
    }
    matched_counts = {key: 0 for key in redteam_keys}

    next_report = 5_000_000
    for batch in group_atomic_batches(iter_auth_events(config.dataset.auth_path)):
        if batch.timestamp >= config.subset.end_time_seconds:
            break
        last_event_id = batch.events[-1].event_id
        if progress is not None and last_event_id >= next_report:
            progress(
                f"Subset scan: {last_event_id:,} logons; "
                f"selected {sum(len(value) for value in rows.values()):,}"
            )
            next_report += 5_000_000
        selected_events = []
        selected_splits: list[SplitName] = []
        pending_benign_counts: dict[SplitName, int] = {
            "train": 0,
            "validation": 0,
            "test": 0,
        }
        batch_match_counts = Counter(
            key
            for event in batch.events
            if (key := event_key(event)) in redteam_keys
        )
        for key, count in batch_match_counts.items():
            matched_counts[key] += count
        for event in batch.events:
            key = event_key(event)
            match_count = batch_match_counts.get(key, 0)
            if match_count > 1:
                # The published key cannot identify one of several identical
                # authentication rows. Exclude all candidates from both labels
                # and causal feature state rather than assign ground truth
                # arbitrarily or contaminate label-0 evaluation.
                continue
            label = int(match_count == 1)
            split = assign_split(event.timestamp, config.split)
            if not _select(
                split,
                event.event_id,
                label,
                benign_counts[split] + pending_benign_counts[split],
                config,
            ):
                continue
            selected_events.append(replace(event, label=label))
            selected_splits.append(split)
            if not label:
                pending_benign_counts[split] += 1

        for split, count in pending_benign_counts.items():
            benign_counts[split] += count

        if selected_events:
            selected_batch = EventBatch(tuple(selected_events))
            features = feature_state.transform(selected_batch)
            for labelled, split, feature_row in zip(
                selected_events,
                selected_splits,
                features,
                strict=True,
            ):
                row: dict[str, object] = {
                    "event_id": labelled.event_id,
                    "timestamp": labelled.timestamp,
                    "source_user": labelled.source_user,
                    "source_host": labelled.source_host,
                    "destination_host": labelled.destination_host,
                    "authentication_type": labelled.authentication_type,
                    "logon_type": labelled.logon_type,
                    "success": labelled.success,
                    "label": labelled.label,
                    "split": split,
                }
                row.update(
                    {
                        name: float(value)
                        for name, value in zip(feature_columns, feature_row, strict=True)
                    }
                )
                rows[split].append(row)
            feature_state.observe(selected_batch)


    unmatched = [key for key, count in matched_counts.items() if count == 0]
    ambiguous = [key for key, count in matched_counts.items() if count > 1]
    redteam_join = {
        "matched_unique_keys": sum(count == 1 for count in matched_counts.values()),
        "unmatched_unique_keys": len(unmatched),
        "ambiguous_unique_keys": len(ambiguous),
        "ambiguous_auth_rows": sum(matched_counts[key] for key in ambiguous),
        "labelled_auth_rows": sum(count == 1 for count in matched_counts.values()),
        "policy": (
            "evaluate only published unique keys with exactly one authentication "
            "match; exclude absent and ambiguous keys"
        ),
    }

    output_dir = config.dataset.processed_dir
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f"{output_dir.name}.staging-", dir=output_dir.parent)
    )
    split_counts: dict[str, int] = {
        split: len(split_rows) for split, split_rows in rows.items()
    }
    split_benign_counts: dict[str, int] = {
        str(split): count for split, count in benign_counts.items()
    }
    split_positive_counts: dict[str, int] = {
        split: sum(cast(int, row["label"]) for row in split_rows)
        for split, split_rows in rows.items()
    }
    event_id_hashes: dict[str, str] = {
        split: _id_hash([cast(int, row["event_id"]) for row in split_rows])
        for split, split_rows in rows.items()
    }
    source_hashes = {
        "auth": _sha256(config.dataset.auth_path),
        "redteam": _sha256(config.dataset.redteam_path),
    }
    labelled_event_count = sum(split_positive_counts.values())
    manifest_data: dict[str, object] = {
        "dataset_name": config.dataset.name,
        "source_hashes": source_hashes,
        "event_count": sum(split_counts.values()),
        "split_counts": split_counts,
        "split_benign_counts": split_benign_counts,
        "split_positive_counts": split_positive_counts,
        "labelled_event_count": labelled_event_count,
        "redteam_label_rows": {
            "raw": redteam_report.raw_row_count,
            "unique_keys": redteam_report.unique_key_count,
            "duplicate_rows": redteam_report.duplicate_row_count,
        },
        "redteam_join": redteam_join,
        "event_id_hashes": event_id_hashes,
        "feature_columns": feature_columns,
        "split": config.split.model_dump(mode="json"),
        "subset": config.subset.model_dump(mode="json"),
        "selection": {
            "benign_cap_rule": "max_*_events limit benign rows only",
            "benign_rule": (
                "event_id modulo benign_stride equals zero, subject to per-split benign cap"
            ),
            "horizon": "[0, end_time_seconds)",
            "positive_rule": (
                "retain every unique published red-team key with exactly one "
                "authentication match without consuming benign capacity; exclude "
                "absent and ambiguous keys"
            ),
            "scope": "deterministic enriched case-control subset",
        },
        "feature_version": config.feature_version,
        "vocabulary": {
            "authentication_types": vocabulary.authentication_types,
            "logon_types": vocabulary.logon_types,
        },
    }

    parquet_hashes: dict[str, str] = {}
    try:
        for split, split_rows in rows.items():
            if not split_rows:
                raise ValueError(f"selected {split} split is empty")
            frame = pl.DataFrame(split_rows).sort(["timestamp", "event_id"])
            numeric_features = frame.select(feature_columns).to_numpy()
            if not np.isfinite(numeric_features).all():
                raise ValueError(f"{split} contains non-finite features")
            parquet_path = temporary / f"{split}.parquet"
            frame.write_parquet(parquet_path, compression="zstd")
            parquet_hashes[split] = _sha256(parquet_path)
        manifest_data["parquet_hashes"] = parquet_hashes
        dataset_hash = dataset_identity_hash(manifest_data)
        manifest_data["dataset_hash"] = dataset_hash
        (temporary / "subset_manifest.json").write_text(
            json.dumps(manifest_data, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        backup = output_dir.with_name(f"{output_dir.name}.previous")
        if backup.exists():
            shutil.rmtree(backup)
        if output_dir.exists():
            output_dir.replace(backup)
        temporary.replace(output_dir)
        if backup.exists():
            shutil.rmtree(backup)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise

    return DatasetManifest(
        dataset_name=config.dataset.name,
        output_dir=output_dir,
        dataset_hash=dataset_hash,
        source_hashes=source_hashes,
        parquet_hashes=parquet_hashes,
        event_count=sum(split_counts.values()),
        split_counts=split_counts,
        split_benign_counts=split_benign_counts,
        split_positive_counts=split_positive_counts,
        labelled_event_count=labelled_event_count,
        event_id_hashes=event_id_hashes,
        feature_columns=feature_columns,
    )
