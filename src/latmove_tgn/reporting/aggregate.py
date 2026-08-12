"""Aggregate immutable runs and atomically build the results package."""

import csv
import hashlib
import json
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import numpy as np
import polars as pl
import yaml
from numpy.typing import NDArray

from latmove_tgn.config import AppConfig, load_config
from latmove_tgn.data.reconciliation import RedTeamReconciliation
from latmove_tgn.evaluation.run_repository import validate_run
from latmove_tgn.evaluation.run_set import (
    config_fingerprint,
    load_active_run_set,
    validate_active_run_set_records,
)
from latmove_tgn.reporting.figures import (
    write_figures,
    write_precision_recall_figure,
)
from latmove_tgn.reporting.summary import write_summary
from latmove_tgn.reporting.tables import (
    write_comparison_tables,
    write_csv,
    write_paper_comparison_tables,
)
from latmove_tgn.reporting.validate import validate_results

REPORTING_SEED = 2026
PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True, slots=True)
class SummaryStatistics:
    count: int
    mean: float
    standard_deviation: float
    minimum: float
    maximum: float


@dataclass(frozen=True, slots=True)
class RunRecord:
    run_dir: Path
    run_id: str
    dataset_name: str
    dataset_hash: str
    model_name: str
    seed: int
    alert_budget_per_million: int
    validation_event_count: int
    target_validation_alert_count: int
    achieved_validation_alert_count: int
    achieved_validation_alerts_per_million: float
    threshold: float
    threshold_semantics: str
    event_metrics: dict[str, object]
    path_metrics: dict[str, object]
    runtime_seconds: float
    memory_delta_mb: float
    test_event_count: int
    alert_count: int
    split_event_counts: dict[str, int]
    labelled_event_count: int
    source_hashes: dict[str, str]
    redteam_label_rows: dict[str, int] = field(default_factory=dict)
    redteam_join: dict[str, int | str] = field(default_factory=dict)
    feature_version: str = "unavailable"
    git_revision: str = "unavailable"
    observed_device: str = "unavailable"


def aggregate_values(values: tuple[float, ...]) -> SummaryStatistics:
    if not values:
        raise ValueError("cannot aggregate an empty value sequence")
    array = np.asarray(values, dtype=np.float64)
    return SummaryStatistics(
        count=len(values),
        mean=float(np.mean(array)),
        standard_deviation=float(np.std(array, ddof=1)) if len(values) > 1 else 0.0,
        minimum=float(np.min(array)),
        maximum=float(np.max(array)),
    )


def bootstrap_confidence_interval(
    values: NDArray[np.float64],
    seed: int,
    samples: int = 2_000,
) -> tuple[float, float]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1 or array.size == 0:
        raise ValueError("bootstrap values must be a non-empty vector")
    if array.size == 1:
        return float(array[0]), float(array[0])
    generator = np.random.default_rng(seed)
    resampled = generator.choice(array, size=(samples, array.size), replace=True)
    means = np.mean(resampled, axis=1)
    low, high = np.quantile(means, (0.025, 0.975))
    return float(low), float(high)


def _load_records(
    run_root: Path,
    expected_run_ids: Sequence[str] | None = None,
) -> list[RunRecord]:
    if expected_run_ids is None:
        run_dirs = sorted(path for path in run_root.iterdir() if path.is_dir())
    else:
        if len(set(expected_run_ids)) != len(expected_run_ids):
            raise ValueError("duplicate expected run IDs")
        run_dirs = []
        for run_id in expected_run_ids:
            candidate = run_root / run_id
            if Path(run_id).name != run_id or run_id in {"", ".", ".."}:
                raise ValueError(f"invalid expected run ID: {run_id}")
            if not candidate.is_dir():
                raise ValueError(f"expected run artifact is missing: {run_id}")
            run_dirs.append(candidate)
    records = []
    for run_dir in run_dirs:
        validation = validate_run(run_dir)
        if not validation.passed:
            raise ValueError(f"invalid run {run_dir.name}: {validation.errors}")
        manifest = json.loads((run_dir / "manifest.json").read_text())
        event_metrics = json.loads((run_dir / "event_metrics.json").read_text())
        path_metrics = json.loads((run_dir / "path_metrics.json").read_text())
        timing = json.loads((run_dir / "timing.json").read_text())
        memory = json.loads((run_dir / "memory.json").read_text())
        environment = json.loads((run_dir / "environment.json").read_text())
        reconciliation = RedTeamReconciliation.from_payloads(
            manifest.get("redteam_label_rows"),
            manifest.get("redteam_join"),
            manifest.get("labelled_event_count"),
        )
        record = RunRecord(
            run_dir=run_dir,
            run_id=str(manifest["run_id"]),
            dataset_name=str(manifest["dataset_name"]),
            dataset_hash=str(manifest["dataset_hash"]),
            model_name=str(manifest["model_name"]),
            seed=int(manifest["seed"]),
            alert_budget_per_million=int(manifest["alert_budget_per_million"]),
            validation_event_count=int(manifest["validation_event_count"]),
            target_validation_alert_count=int(
                manifest["target_validation_alert_count"]
            ),
            achieved_validation_alert_count=int(
                manifest["achieved_validation_alert_count"]
            ),
            achieved_validation_alerts_per_million=float(
                manifest["achieved_validation_alerts_per_million"]
            ),
            threshold=float(manifest["threshold"]),
            threshold_semantics=str(manifest["threshold_semantics"]),
            event_metrics=cast(dict[str, object], event_metrics),
            path_metrics=cast(dict[str, object], path_metrics),
            runtime_seconds=float(timing["total_seconds"]),
            memory_delta_mb=float(memory["rss_delta_bytes"]) / (1024 * 1024),
            test_event_count=int(manifest["event_count"]),
            alert_count=int(manifest["alert_count"]),
            split_event_counts={
                str(name): int(cast(int | str, value))
                for name, value in cast(
                    dict[str, int], manifest["split_event_counts"]
                ).items()
            },
            labelled_event_count=int(manifest["labelled_event_count"]),
            source_hashes={
                str(name): str(value)
                for name, value in cast(
                    dict[str, object], manifest["source_hashes"]
                ).items()
            },
            redteam_label_rows=reconciliation.label_rows_payload(),
            redteam_join=reconciliation.join_payload(),
            feature_version=str(manifest["feature_version"]),
            git_revision=str(manifest["git_revision"]),
            observed_device=str(environment.get("execution_device", "unavailable")),
        )
        if expected_run_ids is not None and record.run_id != run_dir.name:
            raise ValueError(
                "expected run ID does not match immutable artifact manifest: "
                f"{run_dir.name}"
            )
        records.append(record)
    if not records:
        raise ValueError(f"no run artifacts found in {run_root}")
    return records


def _assert_distinct_records(records: Sequence[RunRecord]) -> None:
    run_ids: set[str] = set()
    combinations: set[tuple[str, int, int]] = set()
    reconciliation_by_dataset: dict[
        tuple[str, str], tuple[dict[str, int], dict[str, int | str]]
    ] = {}
    for record in records:
        if record.run_id in run_ids:
            raise ValueError(f"duplicate run ID: {record.run_id}")
        run_ids.add(record.run_id)
        combination = (
            record.model_name,
            record.seed,
            record.alert_budget_per_million,
        )
        if combination in combinations:
            raise ValueError(f"duplicate model/seed/budget tuple: {combination}")
        combinations.add(combination)
        dataset = (record.dataset_name, record.dataset_hash)
        reconciliation = (record.redteam_label_rows, record.redteam_join)
        expected = reconciliation_by_dataset.setdefault(dataset, reconciliation)
        if reconciliation != expected:
            raise ValueError(
                "selected runs have inconsistent red-team reconciliation"
            )


def _selected_run_config(records: Sequence[RunRecord]) -> AppConfig:
    configs = []
    fingerprints = set()
    for record in records:
        try:
            raw = yaml.safe_load(
                (record.run_dir / "config.yaml").read_text(encoding="utf-8")
            )
            run_config = AppConfig.model_validate(raw)
        except (OSError, ValueError, yaml.YAMLError) as error:
            raise ValueError(
                f"selected run has an invalid configuration: {record.run_id}"
            ) from error
        configs.append(run_config)
        fingerprints.add(config_fingerprint(run_config))
    if len(fingerprints) != 1:
        raise ValueError("selected runs have inconsistent configuration fingerprints")
    return configs[0]


def _metric(record: RunRecord, name: str) -> float:
    value = record.event_metrics.get(name)
    if value is None:
        raise ValueError(f"{record.run_id} metric {name} is unavailable")
    if not isinstance(value, (int, float)):
        raise ValueError(f"{record.run_id} metric {name} is not numeric")
    return float(value)


def _optional_metric(record: RunRecord, name: str) -> float | None:
    value = record.event_metrics.get(name)
    if value is None:
        return None
    if not isinstance(value, (int, float)):
        raise ValueError(f"{record.run_id} metric {name} is not numeric")
    return float(value)


def _aggregate_records(
    records: list[RunRecord],
    bootstrap_samples: int = 2_000,
) -> list[dict[str, object]]:
    groups: dict[tuple[str, str, str, int], list[RunRecord]] = defaultdict(list)
    for record in records:
        groups[
            (
                record.dataset_name,
                record.dataset_hash,
                record.model_name,
                record.alert_budget_per_million,
            )
        ].append(record)
    rows = []
    for (
        dataset_name,
        dataset_hash,
        model_name,
        budget,
    ), group in sorted(groups.items()):
        seeds = sorted(record.seed for record in group)
        row: dict[str, object] = {
            "dataset_name": dataset_name,
            "dataset_hash": dataset_hash,
            "model_name": model_name,
            "alert_budget_per_million": budget,
            "configured_alert_budget_per_million": budget,
            "seed_count": len(seeds),
            "seeds": seeds,
            "validation_event_count": group[0].validation_event_count,
            "target_validation_alert_count": group[0].target_validation_alert_count,
            "achieved_validation_alert_counts": [
                record.achieved_validation_alert_count
                for record in sorted(group, key=lambda item: item.seed)
            ],
            "achieved_validation_alerts_per_million": [
                record.achieved_validation_alerts_per_million
                for record in sorted(group, key=lambda item: item.seed)
            ],
            "thresholds": [
                record.threshold for record in sorted(group, key=lambda item: item.seed)
            ],
            "threshold_semantics": [
                record.threshold_semantics
                for record in sorted(group, key=lambda item: item.seed)
            ],
        }
        if any(
            record.validation_event_count != group[0].validation_event_count
            or record.target_validation_alert_count
            != group[0].target_validation_alert_count
            for record in group
        ):
            raise ValueError("comparison group has inconsistent validation target provenance")
        metrics = {
            "precision": tuple(_metric(record, "precision") for record in group),
            "recall": tuple(_metric(record, "recall") for record in group),
            "f1": tuple(_metric(record, "f1") for record in group),
            "average_precision": tuple(
                _metric(record, "average_precision") for record in group
            ),
            "false_alerts": tuple(
                _metric(record, "false_alerts_per_million") for record in group
            ),
            "runtime_seconds": tuple(record.runtime_seconds for record in group),
            "memory_delta_mb": tuple(record.memory_delta_mb for record in group),
        }
        for metric_name, values in metrics.items():
            summary = aggregate_values(values)
            low, high = bootstrap_confidence_interval(
                np.asarray(values),
                seed=REPORTING_SEED,
                samples=bootstrap_samples,
            )
            row[f"{metric_name}_mean"] = summary.mean
            row[f"{metric_name}_std"] = summary.standard_deviation
            row[f"{metric_name}_ci_low"] = low
            row[f"{metric_name}_ci_high"] = high
        observed_delays = tuple(
            delay
            for record in group
            if (delay := _optional_metric(record, "detection_delay_seconds"))
            is not None
        )
        row["detection_delay_observed_count"] = len(observed_delays)
        if observed_delays:
            summary = aggregate_values(observed_delays)
            low, high = bootstrap_confidence_interval(
                np.asarray(observed_delays),
                seed=REPORTING_SEED,
                samples=bootstrap_samples,
            )
            row["detection_delay_mean"] = summary.mean
            row["detection_delay_std"] = summary.standard_deviation
            row["detection_delay_ci_low"] = low
            row["detection_delay_ci_high"] = high
        else:
            row["detection_delay_mean"] = None
            row["detection_delay_std"] = None
            row["detection_delay_ci_low"] = None
            row["detection_delay_ci_high"] = None
        rows.append(row)
    return rows


def _per_seed_rows(records: list[RunRecord]) -> list[dict[str, object]]:
    return [
        {
            "run_id": record.run_id,
            "dataset_name": record.dataset_name,
            "dataset_hash": record.dataset_hash,
            "model_name": record.model_name,
            "seed": record.seed,
            "alert_budget_per_million": record.alert_budget_per_million,
            "configured_alert_budget_per_million": record.alert_budget_per_million,
            "validation_event_count": record.validation_event_count,
            "target_validation_alert_count": record.target_validation_alert_count,
            "achieved_validation_alert_count": record.achieved_validation_alert_count,
            "achieved_validation_alerts_per_million": (
                record.achieved_validation_alerts_per_million
            ),
            "threshold": record.threshold,
            "threshold_semantics": record.threshold_semantics,
            "precision": _metric(record, "precision"),
            "recall": _metric(record, "recall"),
            "f1": _metric(record, "f1"),
            "average_precision": _metric(record, "average_precision"),
            "false_alerts_per_million": _metric(
                record,
                "false_alerts_per_million",
            ),
            "detection_delay_seconds": _optional_metric(
                record,
                "detection_delay_seconds",
            ),
            "runtime_seconds": record.runtime_seconds,
            "memory_delta_mb": record.memory_delta_mb,
        }
        for record in sorted(
            records,
            key=lambda item: (
                item.dataset_name,
                item.model_name,
                item.alert_budget_per_million,
                item.seed,
            ),
        )
    ]


def _write_per_seed(rows: list[dict[str, object]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _dataset_statistics(records: list[RunRecord]) -> list[dict[str, object]]:
    rows = []
    seen = set()
    for record in records:
        key = (record.dataset_name, record.dataset_hash)
        if key in seen:
            continue
        seen.add(key)
        split_counts = record.split_event_counts
        rows.append(
            {
                "dataset_name": record.dataset_name,
                "dataset_hash": record.dataset_hash,
                "train_event_count": split_counts["train"],
                "validation_event_count": split_counts["validation"],
                "test_event_count": split_counts["test"],
                "total_selected_event_count": sum(split_counts.values()),
                "labelled_event_count": record.labelled_event_count,
                "redteam_raw_label_rows": record.redteam_label_rows.get("raw", 0),
                "redteam_unique_label_keys": record.redteam_label_rows.get(
                    "unique_keys", 0
                ),
                "redteam_duplicate_label_rows": record.redteam_label_rows.get(
                    "duplicate_rows", 0
                ),
                "redteam_matched_unique_keys": record.redteam_join.get(
                    "matched_unique_keys", 0
                ),
                "redteam_unmatched_unique_keys": record.redteam_join.get(
                    "unmatched_unique_keys", 0
                ),
                "redteam_ambiguous_unique_keys": record.redteam_join.get(
                    "ambiguous_unique_keys", 0
                ),
                "redteam_ambiguous_auth_rows": record.redteam_join.get(
                    "ambiguous_auth_rows", 0
                ),
                "auth_sha256": record.source_hashes["auth"],
                "redteam_sha256": record.source_hashes["redteam"],
                "note": (
                    "LANL/fixture event-level labels; complete path ground truth "
                    "is reported separately"
                ),
            }
        )
    return rows


def _path_rows(records: list[RunRecord]) -> list[dict[str, object]]:
    rows = []
    for record in records:
        rows.append(
            {
                "run_id": record.run_id,
                "dataset_name": record.dataset_name,
                "model_name": record.model_name,
                "seed": record.seed,
                "available": record.path_metrics.get("available", False),
                "ground_truth_status": (
                    "unavailable: LANL/fixture runs have no complete path truth"
                ),
                "reconstruction_status": (
                    "exploratory unvalidated alert sequence"
                ),
                "scenario_detection_rate": record.path_metrics.get(
                    "scenario_detection_rate"
                ),
                "true_edge_coverage": record.path_metrics.get(
                    "true_edge_coverage"
                ),
                "exact_path_recovery": record.path_metrics.get(
                    "exact_path_recovery"
                ),
                "unseen_technique_recall": record.path_metrics.get(
                    "unseen_technique_recall"
                ),
            }
        )
    return rows


def _precision_recall_series(
    records: list[RunRecord],
) -> list[tuple[str, int, NDArray[np.int64], NDArray[np.float64]]]:
    minimum_budget = min(record.alert_budget_per_million for record in records)
    series = []
    for record in records:
        if record.alert_budget_per_million != minimum_budget:
            continue
        scores = pl.read_parquet(record.run_dir / "scores.parquet")
        series.append(
            (
                record.model_name,
                record.seed,
                scores["label"].to_numpy().astype(np.int64),
                scores["anomaly_score"].to_numpy().astype(np.float64),
            )
        )
    return series


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _quote_powershell_argument(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _config_source_provenance(
    config_source: Path | None,
) -> tuple[dict[str, str], str | None]:
    if config_source is None:
        return (
            {
                "status": "unavailable",
                "reason": "no durable configuration source was recorded",
            },
            None,
        )
    resolved_source = config_source.expanduser().resolve()
    try:
        relative_source = resolved_source.relative_to(PROJECT_ROOT)
    except ValueError:
        source_kind = "absolute"
        stored_source = str(resolved_source)
        command_source = stored_source
    else:
        source_kind = "repository-relative"
        stored_source = relative_source.as_posix()
        command_source = str(relative_source)
    rebuild_command = (
        ".\\run_project.ps1 -Config "
        f"{_quote_powershell_argument(command_source)} -ReuseArtifacts"
    )
    return (
        {
            "status": "available",
            "kind": source_kind,
            "path": stored_source,
        },
        rebuild_command,
    )


def _provenance_payload(
    records: list[RunRecord],
    config: AppConfig,
    active_run_set: dict[str, object] | None,
    config_source: Path | None,
) -> dict[str, object]:
    source_run_ids = sorted(record.run_id for record in records)
    dataset_identity = []
    seen_datasets: set[tuple[str, str]] = set()
    for record in records:
        key = (record.dataset_name, record.dataset_hash)
        if key in seen_datasets:
            continue
        seen_datasets.add(key)
        dataset_identity.append(
            {
                "dataset_name": record.dataset_name,
                "dataset_hash": record.dataset_hash,
                "feature_version": record.feature_version,
                "source_hashes": record.source_hashes,
                "redteam_label_rows": record.redteam_label_rows,
                "redteam_join": record.redteam_join,
            }
        )
    run_set: dict[str, object] = {
        "source_run_ids": source_run_ids,
        "models": sorted({record.model_name for record in records}),
        "seeds": sorted({record.seed for record in records}),
        "configured_alert_budgets_per_million": sorted(
            {record.alert_budget_per_million for record in records}
        ),
    }
    if active_run_set is not None:
        run_set["active_run_set_manifest"] = active_run_set
    config_source_provenance, rebuild_command = _config_source_provenance(
        config_source
    )
    return {
        "config_fingerprint": config_fingerprint(config),
        "config_source": config_source_provenance,
        "run_set": run_set,
        "dataset_identity": dataset_identity,
        "git_revisions": sorted({record.git_revision for record in records}),
        "configured_devices": [config.experiment.device],
        "observed_devices": sorted(
            {record.observed_device for record in records}
        ),
        "alert_targets": [
            {
                "run_id": record.run_id,
                "configured_alert_budget_per_million": (
                    record.alert_budget_per_million
                ),
                "validation_event_count": record.validation_event_count,
                "target_validation_alert_count": (
                    record.target_validation_alert_count
                ),
                "achieved_validation_alert_count": (
                    record.achieved_validation_alert_count
                ),
                "achieved_validation_alerts_per_million": (
                    record.achieved_validation_alerts_per_million
                ),
            }
            for record in sorted(records, key=lambda item: item.run_id)
        ],
        "evaluation_scope": {
            "sampling": "enriched_case_control",
            "label_scope": (
                "published red-team positives plus deterministically sampled "
                "label-0 authentication context"
            ),
            "subset": config.subset.model_dump(mode="json"),
        },
        "false_alert_denominator": (
            "label-0 (unlabelled) test events; these are not confirmed benign"
        ),
        "regeneration": {
            "delete_command": (
                "Remove-Item -LiteralPath .\\results -Recurse -Force"
            ),
            "rebuild_command": (
                rebuild_command
            ),
        },
    }


def _results_readme(
    provenance: dict[str, object],
    generated_paths: list[str],
) -> str:
    run_set = cast(dict[str, object], provenance["run_set"])
    source_run_ids = cast(list[str], run_set["source_run_ids"])
    targets = cast(list[dict[str, object]], provenance["alert_targets"])
    regeneration = cast(dict[str, object], provenance["regeneration"])
    config_source = cast(dict[str, str], provenance["config_source"])
    dataset_identity = cast(list[dict[str, object]], provenance["dataset_identity"])
    rebuild_command = regeneration["rebuild_command"]
    if isinstance(rebuild_command, str):
        config_source_line = f"Configuration source: `{config_source['path']}`\n\n"
        regeneration_text = (
            "```powershell\n"
            f"{regeneration['delete_command']}\n"
            f"{rebuild_command}\n"
            "```\n"
        )
    else:
        reason = config_source["reason"]
        config_source_line = f"Configuration source: unavailable ({reason}).\n\n"
        regeneration_text = (
            "```powershell\n"
            f"{regeneration['delete_command']}\n"
            "```\n\n"
            f"Exact rebuild command unavailable: {reason}.\n"
        )
    target_lines = "\n".join(
        "- "
        f"`{target['run_id']}`: configured target "
        f"{target['configured_alert_budget_per_million']} per million "
        f"({target['target_validation_alert_count']} of "
        f"{target['validation_event_count']} validation events); achieved "
        f"validation alerts {target['achieved_validation_alert_count']} "
        f"({target['achieved_validation_alerts_per_million']} per million)."
        for target in targets
    )
    artifact_lines = "\n".join(
        f"- `{path}`" for path in sorted({*generated_paths, "README.md", "manifest.json"})
    )
    reconciliation_lines = "\n".join(
        "- "
        f"`{identity['dataset_name']}` / `{identity['dataset_hash']}`: "
        f"label rows {cast(dict[str, int], identity['redteam_label_rows'])}; "
        f"join {cast(dict[str, int | str], identity['redteam_join'])}."
        for identity in dataset_identity
    )
    return (
        "# Reproducible results\n\n"
        "This directory is generated from validated immutable run artifacts by "
        "`scripts/build_results.py`. Do not edit metric values manually.\n\n"
        "## Exact source identity\n\n"
        f"Configuration fingerprint: `{provenance['config_fingerprint']}`\n\n"
        + config_source_line
        + "Immutable source runs:\n\n"
        + "\n".join(f"- `{run_id}`" for run_id in source_run_ids)
        + "\n\n## Alert-target provenance\n\n"
        + target_lines
        + "\n\n## Red-team reconciliation\n\n"
        + reconciliation_lines
        + "\n\n## Scope and interpretation\n\n"
        "The dataset is a deterministic enriched case-control subset, not a "
        "prevalence-preserving sample. False alerts per million use label-0 "
        "(unlabelled) test events as the denominator; those events are not "
        "confirmed benign. LANL has no complete path truth. Reconstructed "
        "alert sequences are exploratory and unvalidated, and the production "
        "experiment matrix does not run the optional controlled-scenario "
        "protocol assets. Published red-team labels are evaluated only when a "
        "unique four-field key has exactly one authentication match; keys "
        "unmatched in the eligible `LogOn` horizon and ambiguous keys are "
        "excluded and counted in `dataset_statistics.csv`.\n\n"
        "CPU wall-clock measurements are descriptive for the recorded device "
        "and software environment. They are not hardware-independent speed "
        "claims; threshold variants that share scoring also share recorded "
        "runtime.\n\n"
        "`tgn_no_memory` removes persistent memory-derived temporal state and "
        "therefore removes memory-derived temporal-neighbour context as well.\n\n"
        "## Artifact map\n\n"
        + artifact_lines
        + "\n\n## Delete and regenerate from the repository root\n\n"
        + regeneration_text
    )


def build_results(
    run_root: Path,
    output_dir: Path,
    *,
    expected_run_ids: Sequence[str] | None = None,
    config: AppConfig | None = None,
    config_source: Path | None = None,
    run_set_manifest: Path | None = None,
) -> dict[str, object]:
    """Build and atomically publish a complete results package."""

    active_run_set: dict[str, object] | None = None
    if run_set_manifest is not None:
        if config is None:
            raise ValueError("config is required when validating an active run set")
        active_run_set = load_active_run_set(config, run_set_manifest)
        active_run_ids = active_run_set["expected_run_ids"]
        if not isinstance(active_run_ids, list) or any(
            not isinstance(run_id, str) for run_id in active_run_ids
        ):
            raise ValueError("active run-set expected_run_ids are invalid")
        if expected_run_ids is not None and tuple(active_run_ids) != tuple(expected_run_ids):
            raise ValueError("expected_run_ids do not match active run set")
        expected_run_ids = active_run_ids
    records = _load_records(run_root, expected_run_ids)
    _assert_distinct_records(records)
    selected_config = _selected_run_config(records)
    if config is not None and config_fingerprint(config) != config_fingerprint(
        selected_config
    ):
        raise ValueError("provided configuration does not match selected run configuration")
    config = selected_config
    resolved_config_source: Path | None = None
    if config_source is not None:
        resolved_config_source = config_source.expanduser().resolve()
        if not resolved_config_source.is_file():
            raise ValueError(
                f"configuration source does not exist: {resolved_config_source}"
            )
        persisted_config = load_config(resolved_config_source)
        if config_fingerprint(persisted_config) != config_fingerprint(config):
            raise ValueError(
                "configuration source does not match selected run configuration"
            )
    if active_run_set is not None and config is not None:
        validate_active_run_set_records(config, active_run_set, records)
    bootstrap_samples = config.experiment.bootstrap_samples
    rows = _aggregate_records(records, bootstrap_samples=bootstrap_samples)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f"{output_dir.name}.staging-", dir=output_dir.parent)
    )
    try:
        write_comparison_tables(rows, staging / "tables")
        write_paper_comparison_tables(rows, staging / "tables")
        write_csv(_path_rows(records), staging / "tables" / "path_metrics.csv")
        write_csv(
            _dataset_statistics(records),
            staging / "dataset_statistics.csv",
        )
        _write_per_seed(_per_seed_rows(records), staging / "per_seed" / "metrics.csv")
        write_figures(rows, staging / "figures")
        write_precision_recall_figure(
            _precision_recall_series(records),
            staging / "figures",
        )
        summary = write_summary(rows, staging)
        (staging / "summary.json").write_text(
            json.dumps(summary, indent=2),
            encoding="utf-8",
        )
        provenance = _provenance_payload(
            records,
            config,
            active_run_set,
            resolved_config_source,
        )
        (staging / "limitations.md").write_text(
            "# Limitations\n\n"
            "LANL has sparse event-level red-team labels from one simulated intrusion "
            "and no attack-family ground truth. LANL has no complete path truth; "
            "`paths.json` contains unvalidated reconstructed alert sequences for "
            "exploratory inspection, not measured path recovery. The production "
            "experiment matrix does not run the controlled scenario; its code and "
            "fixtures remain optional standalone protocol assets. The enriched "
            "case-control subset is not prevalence-preserving, label-0 events are not "
            "confirmed benign, and published label keys unmatched among eligible "
            "`LogOn` rows in the fixed horizon or matching multiple rows are excluded "
            "with reconciliation counts "
            "in `dataset_statistics.csv`. Runtime is device-specific, and anomaly scores do not "
            "guarantee zero-day detection.\n",
            encoding="utf-8",
        )
        generated_paths = [
            path.relative_to(staging).as_posix()
            for path in staging.rglob("*")
            if path.is_file()
        ]
        (staging / "README.md").write_text(
            _results_readme(provenance, generated_paths),
            encoding="utf-8",
        )
        artifact_hashes = {
            str(path.relative_to(staging)).replace("\\", "/"): _sha256(path)
            for path in sorted(staging.rglob("*"))
            if path.is_file()
        }
        manifest = {
            "generated_at_utc": datetime.now(UTC).isoformat(),
            "reporting_seed": REPORTING_SEED,
            "bootstrap_samples": bootstrap_samples,
            "source_run_ids": sorted(record.run_id for record in records),
            "dataset_hashes": sorted({record.dataset_hash for record in records}),
            **provenance,
            "artifact_map": sorted([*artifact_hashes, "manifest.json"]),
            "artifact_hashes": artifact_hashes,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )
        validation = validate_results(staging)
        if not validation.passed:
            raise ValueError(f"generated results are invalid: {validation.errors}")
        backup = output_dir.with_name(f"{output_dir.name}.previous")
        if backup.exists():
            shutil.rmtree(backup)
        if output_dir.exists():
            output_dir.replace(backup)
        staging.replace(output_dir)
        if backup.exists():
            shutil.rmtree(backup)
        return manifest
    except Exception:
        if staging.exists():
            shutil.rmtree(staging)
        raise
