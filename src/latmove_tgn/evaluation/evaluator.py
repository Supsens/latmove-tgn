"""Leakage-safe experiment protocol and immutable run creation."""

import hashlib
import json
import shutil
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal, cast

import numpy as np
import polars as pl
import psutil
import yaml
from numpy.typing import NDArray

from latmove_tgn.config import AppConfig
from latmove_tgn.contracts import (
    AlertEdge,
    AlertThresholdRule,
    AuthEvent,
    EventBatch,
    RunManifest,
    SuspiciousPath,
)
from latmove_tgn.evaluation.environment import environment_snapshot, git_revision
from latmove_tgn.evaluation.event_metrics import EventMetrics, compute_event_metrics
from latmove_tgn.evaluation.path_metrics import compute_path_metrics
from latmove_tgn.evaluation.run_repository import validate_run
from latmove_tgn.evaluation.run_set import write_active_run_set
from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)
from latmove_tgn.features.scaling import SCALING_VERSION, feature_statistics, standardize
from latmove_tgn.models.base import EventScorer, ModelBatch, replay_batches
from latmove_tgn.models.feature_models import IsolationForestScorer
from latmove_tgn.models.hyperparams import load_model_hyperparams
from latmove_tgn.models.registry import create_model
from latmove_tgn.paths.builder import build_paths
from latmove_tgn.training.device import resolve_torch_device


@dataclass(frozen=True, slots=True)
class ProtocolResult:
    validation_scores: NDArray[np.float64]
    test_scores: NDArray[np.float64]
    alert_threshold_rule: AlertThresholdRule
    event_metrics: EventMetrics


def _threshold_rule_payload(rule: AlertThresholdRule) -> dict[str, object]:
    return {
        "configured_alert_budget_per_million": rule.configured_budget_per_million,
        "validation_event_count": rule.validation_event_count,
        "target_validation_alert_count": rule.target_alert_count,
        "achieved_validation_alert_count": rule.achieved_alert_count,
        "achieved_validation_alerts_per_million": (
            rule.achieved_validation_alerts_per_million
        ),
        "threshold": rule.threshold,
        "threshold_semantics": rule.threshold_semantics,
    }


def _manifest_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"{name} must be an integer")
    return int(value)


def _manifest_float(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{name} must be numeric")
    return float(value)


def _threshold_rule_from_manifest(manifest: dict[str, object]) -> AlertThresholdRule:
    semantics = str(manifest["threshold_semantics"])
    if semantics not in {"inclusive", "strict"}:
        raise ValueError(f"invalid threshold semantics: {semantics}")
    return AlertThresholdRule(
        configured_budget_per_million=_manifest_int(
            manifest["configured_alert_budget_per_million"],
            "configured_alert_budget_per_million",
        ),
        validation_event_count=_manifest_int(
            manifest["validation_event_count"], "validation_event_count"
        ),
        target_alert_count=_manifest_int(
            manifest["target_validation_alert_count"],
            "target_validation_alert_count",
        ),
        achieved_alert_count=_manifest_int(
            manifest["achieved_validation_alert_count"],
            "achieved_validation_alert_count",
        ),
        achieved_validation_alerts_per_million=_manifest_float(
            manifest["achieved_validation_alerts_per_million"],
            "achieved_validation_alerts_per_million",
        ),
        threshold=_manifest_float(manifest["threshold"], "threshold"),
        threshold_semantics=cast(Literal["inclusive", "strict"], semantics),
    )


def _without_labels(batches: Sequence[ModelBatch]) -> tuple[ModelBatch, ...]:
    return tuple(
        ModelBatch(
            EventBatch(tuple(replace(event, label=0) for event in batch.events.events)),
            batch.features.copy(),
        )
        for batch in batches
    )


def _fingerprint_function(scorer: EventScorer) -> Callable[[], str] | None:
    candidate = getattr(scorer, "parameter_fingerprint", None)
    return cast(Callable[[], str], candidate) if callable(candidate) else None


def execute_protocol(
    scorer: EventScorer,
    train_batches: Sequence[ModelBatch],
    validation_batches: Sequence[ModelBatch],
    test_batches: Sequence[ModelBatch],
    alert_budget_per_million: int,
    checkpoint_path: Path,
) -> ProtocolResult:
    """Fit train-only, tune validation-only, then replay test chronologically."""

    clean_train = _without_labels(train_batches)
    clean_validation = _without_labels(validation_batches)
    clean_test = _without_labels(test_batches)
    fit_batches = train_batches if getattr(scorer, "uses_labels", False) else clean_train
    scorer.fit(fit_batches)
    if isinstance(scorer, IsolationForestScorer):
        scorer.calibrate(clean_validation)
    scorer.reset_state()
    for batch in clean_train:
        scorer.observe(batch)
    validation_scores = replay_batches(scorer, clean_validation)
    threshold_rule = select_threshold_for_alert_budget(
        validation_scores,
        alert_budget_per_million,
    )
    scorer.save(checkpoint_path)
    fingerprint = _fingerprint_function(scorer)
    before = fingerprint() if fingerprint is not None else None
    test_scores = replay_batches(scorer, clean_test)
    after = fingerprint() if fingerprint is not None else None
    if before is not None and after != before:
        raise RuntimeError("learned model weights changed during test replay")
    labels = np.asarray(
        [event.label for batch in test_batches for event in batch.events.events],
        dtype=np.int64,
    )
    timestamps = np.asarray(
        [event.timestamp for batch in test_batches for event in batch.events.events],
        dtype=np.int64,
    )
    return ProtocolResult(
        validation_scores=validation_scores,
        test_scores=test_scores,
        alert_threshold_rule=threshold_rule,
        event_metrics=compute_event_metrics(
            labels,
            test_scores,
            threshold_rule,
            timestamps,
        ),
    )


def _load_batches(
    processed_dir: Path,
    split: str,
    feature_columns: tuple[str, ...],
) -> tuple[ModelBatch, ...]:
    frame = pl.read_parquet(processed_dir / f"{split}.parquet").sort(
        ["timestamp", "event_id"]
    )
    batches = []
    for partition in frame.partition_by("timestamp", maintain_order=True):
        events = tuple(
            AuthEvent(
                event_id=int(row["event_id"]),
                timestamp=int(row["timestamp"]),
                source_user=str(row["source_user"]),
                source_host=str(row["source_host"]),
                destination_host=str(row["destination_host"]),
                authentication_type=str(row["authentication_type"]),
                logon_type=str(row["logon_type"]),
                success=bool(row["success"]),
                label=int(row["label"]),
            )
            for row in partition.iter_rows(named=True)
        )
        features = np.asarray(
            partition.select(feature_columns).to_numpy(),
            dtype=np.float64,
        )
        batches.append(ModelBatch(EventBatch(events), features))
    return tuple(batches)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run_id(
    config: AppConfig,
    dataset_hash: str,
    model_name: str,
    seed: int,
    alert_budget_per_million: int,
) -> str:
    payload = {
        "config": config.model_dump(mode="json"),
        "dataset_hash": dataset_hash,
        "model": model_name,
        "model_hyperparams": load_model_hyperparams(model_name).identity(),
        "seed": seed,
        "alert_budget": alert_budget_per_million,
        "git_revision": git_revision(Path.cwd()),
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return f"{model_name}-s{seed}-b{alert_budget_per_million}-{digest[:10]}"


def _path_payload(path: SuspiciousPath) -> dict[str, object]:
    return {
        "path_id": path.path_id,
        "event_ids": list(path.event_ids),
        "nodes": list(path.nodes),
        "score": path.score,
        "aggregation": path.aggregation,
        "edges": [
            {
                "event_id": edge.event_id,
                "timestamp": edge.timestamp,
                "source": edge.source,
                "destination": edge.destination,
                "score": edge.score,
                "threshold": edge.threshold,
                "threshold_semantics": edge.threshold_semantics,
            }
            for edge in path.edges
        ],
    }


def _publish_run_dir(staging: Path, run_dir: Path) -> None:
    """Atomically publish a staging directory, retrying Windows file locks."""

    last_error: OSError | None = None
    for delay in (0.25, 0.5, 1.0, 2.0, 4.0):
        try:
            staging.replace(run_dir)
            return
        except PermissionError as error:
            last_error = error
            time.sleep(delay)
    try:
        shutil.move(str(staging), str(run_dir))
    except OSError as error:
        raise last_error or error from error


def run_experiment(
    config: AppConfig,
    model_name: str,
    seed: int,
    alert_budget_per_million: int,
    run_root: Path = Path("artifacts/runs"),
) -> RunManifest:
    """Execute one immutable model/seed/budget experiment."""

    dataset_manifest_path = config.dataset.processed_dir / "subset_manifest.json"
    dataset_manifest = json.loads(dataset_manifest_path.read_text(encoding="utf-8"))
    dataset_hash = str(dataset_manifest["dataset_hash"])
    feature_columns = tuple(str(value) for value in dataset_manifest["feature_columns"])
    run_id = _run_id(
        config,
        dataset_hash,
        model_name,
        seed,
        alert_budget_per_million,
    )
    run_dir = run_root / run_id
    if run_dir.exists():
        validation = validate_run(run_dir)
        if not validation.passed:
            raise ValueError(f"existing run is invalid: {validation.errors}")
        manifest_data = json.loads((run_dir / "manifest.json").read_text())
        return RunManifest(
            run_id,
            run_dir,
            model_name,
            config.dataset.name,
            dataset_hash,
            seed,
            _threshold_rule_from_manifest(manifest_data),
        )

    run_root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{run_id}.staging-", dir=run_root))
    process = psutil.Process()
    memory_before = process.memory_info().rss
    started = time.perf_counter()
    try:
        train_batches = _load_batches(
            config.dataset.processed_dir,
            "train",
            feature_columns,
        )
        validation_batches = _load_batches(
            config.dataset.processed_dir,
            "validation",
            feature_columns,
        )
        test_batches = _load_batches(
            config.dataset.processed_dir,
            "test",
            feature_columns,
        )
        feature_mean, feature_std = feature_statistics(train_batches)
        train_batches = standardize(train_batches, feature_mean, feature_std)
        validation_batches = standardize(validation_batches, feature_mean, feature_std)
        test_batches = standardize(test_batches, feature_mean, feature_std)
        scorer = create_model(model_name, seed, config)
        protocol = execute_protocol(
            scorer,
            train_batches,
            validation_batches,
            test_batches,
            alert_budget_per_million,
            staging / "checkpoint" / f"{model_name}.bin",
        )
        validation_events = [
            event for batch in validation_batches for event in batch.events.events
        ]
        pl.DataFrame(
            [
                {
                    "event_id": event.event_id,
                    "timestamp": event.timestamp,
                    "anomaly_score": float(score),
                }
                for event, score in zip(
                    validation_events,
                    protocol.validation_scores,
                    strict=True,
                )
            ]
        ).write_parquet(staging / "validation_scores.parquet", compression="zstd")
        test_events = [
            event for batch in test_batches for event in batch.events.events
        ]
        revision = git_revision(Path.cwd())
        threshold_rule = protocol.alert_threshold_rule
        threshold_payload = _threshold_rule_payload(threshold_rule)
        alert_decisions = apply_alert_threshold(protocol.test_scores, threshold_rule)
        score_rows = [
            {
                "event_id": event.event_id,
                "timestamp": event.timestamp,
                "source": event.source_host,
                "destination": event.destination_host,
                "label": event.label,
                "anomaly_score": float(score),
                **threshold_payload,
                "is_alert": bool(is_alert),
                "model_name": model_name,
                "model_version": revision,
                "run_id": run_id,
            }
            for event, score, is_alert in zip(
                test_events,
                protocol.test_scores,
                alert_decisions,
                strict=True,
            )
        ]
        scores_frame = pl.DataFrame(score_rows)
        scores_frame.write_parquet(staging / "scores.parquet", compression="zstd")
        alerts_frame = scores_frame.filter(pl.col("is_alert")).select(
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
        )
        alerts_frame.write_parquet(staging / "alerts.parquet", compression="zstd")
        alert_edges = tuple(
            AlertEdge(
                event_id=str(row["event_id"]),
                timestamp=int(row["timestamp"]),
                source=str(row["source"]),
                destination=str(row["destination"]),
                score=float(row["anomaly_score"]),
                threshold=float(row["threshold"]),
                threshold_semantics=cast(
                    Literal["inclusive", "strict"],
                    str(row["threshold_semantics"]),
                ),
            )
            for row in alerts_frame.iter_rows(named=True)
        )
        paths = build_paths(alert_edges, config.path)
        (staging / "paths.json").write_text(
            json.dumps([_path_payload(path) for path in paths], indent=2),
            encoding="utf-8",
        )
        (staging / "event_metrics.json").write_text(
            json.dumps(asdict(protocol.event_metrics), indent=2),
            encoding="utf-8",
        )
        (staging / "path_metrics.json").write_text(
            json.dumps(asdict(compute_path_metrics(tuple(paths), ())), indent=2),
            encoding="utf-8",
        )
        elapsed = time.perf_counter() - started
        (staging / "timing.json").write_text(
            json.dumps(
                {
                    "total_seconds": elapsed,
                    "test_events": len(test_events),
                    "test_events_per_second": (
                        len(test_events) / elapsed if elapsed else 0.0
                    ),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        memory_after = process.memory_info().rss
        (staging / "memory.json").write_text(
            json.dumps(
                {
                    "rss_before_bytes": memory_before,
                    "rss_after_bytes": memory_after,
                    "rss_delta_bytes": memory_after - memory_before,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (staging / "environment.json").write_text(
            json.dumps(
                environment_snapshot(
                    Path.cwd(),
                    execution_device=str(
                        resolve_torch_device(config.experiment.device)
                    ),
                ),
                indent=2,
            ),
            encoding="utf-8",
        )
        (staging / "config.yaml").write_text(
            yaml.safe_dump(config.model_dump(mode="json"), sort_keys=True),
            encoding="utf-8",
        )
        manifest_data = {
            "run_id": run_id,
            "model_name": model_name,
            "dataset_name": config.dataset.name,
            "dataset_hash": dataset_hash,
            "source_hashes": dataset_manifest["source_hashes"],
            "split_event_id_hashes": dataset_manifest["event_id_hashes"],
            "split_event_counts": dataset_manifest["split_counts"],
            "labelled_event_count": dataset_manifest["labelled_event_count"],
            "redteam_label_rows": dataset_manifest["redteam_label_rows"],
            "redteam_join": dataset_manifest["redteam_join"],
            "feature_version": config.feature_version,
            "feature_scaling": SCALING_VERSION,
            "feature_mean": [float(value) for value in feature_mean],
            "feature_std": [float(value) for value in feature_std],
            **threshold_payload,
            "alert_budget_per_million": alert_budget_per_million,
            "seed": seed,
            "git_revision": revision,
            "event_count": len(test_events),
            "alert_count": alerts_frame.height,
            "path_count": len(paths),
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest_data, indent=2),
            encoding="utf-8",
        )
        artifact_hashes = {
            str(path.relative_to(staging)).replace("\\", "/"): _sha256(path)
            for path in sorted(staging.rglob("*"))
            if path.is_file()
        }
        (staging / "validation.json").write_text(
            json.dumps(
                {"passed": True, "artifact_hashes": artifact_hashes},
                indent=2,
            ),
            encoding="utf-8",
        )
        _publish_run_dir(staging, run_dir)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise

    validation = validate_run(run_dir)
    if not validation.passed:
        raise RuntimeError(f"created run failed validation: {validation.errors}")
    return RunManifest(
        run_id=run_id,
        run_dir=run_dir,
        model_name=model_name,
        dataset_name=config.dataset.name,
        dataset_hash=dataset_hash,
        seed=seed,
        alert_threshold_rule=protocol.alert_threshold_rule,
    )


def _derive_budget_run(
    config: AppConfig,
    source: RunManifest,
    alert_budget_per_million: int,
    run_root: Path,
) -> RunManifest:
    """Materialize a threshold variant from one fitted model's frozen scores."""

    dataset_manifest = json.loads(
        (config.dataset.processed_dir / "subset_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    dataset_hash = str(dataset_manifest["dataset_hash"])
    run_id = _run_id(
        config,
        dataset_hash,
        source.model_name,
        source.seed,
        alert_budget_per_million,
    )
    run_dir = run_root / run_id
    if run_dir.exists():
        validation = validate_run(run_dir)
        if not validation.passed:
            raise ValueError(f"existing run is invalid: {validation.errors}")
        return RunManifest(
            run_id,
            run_dir,
            source.model_name,
            config.dataset.name,
            dataset_hash,
            source.seed,
            _threshold_rule_from_manifest(
                json.loads((run_dir / "manifest.json").read_text())
            ),
        )

    validation_frame = pl.read_parquet(source.run_dir / "validation_scores.parquet")
    source_scores = pl.read_parquet(source.run_dir / "scores.parquet")
    threshold_rule = select_threshold_for_alert_budget(
        validation_frame["anomaly_score"].to_numpy(),
        alert_budget_per_million,
    )
    labels = source_scores["label"].to_numpy().astype(np.int64)
    scores = source_scores["anomaly_score"].to_numpy().astype(np.float64)
    timestamps = source_scores["timestamp"].to_numpy().astype(np.int64)
    event_metrics = compute_event_metrics(labels, scores, threshold_rule, timestamps)

    run_root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{run_id}.staging-", dir=run_root))
    try:
        shutil.copytree(source.run_dir / "checkpoint", staging / "checkpoint")
        shutil.copy2(
            source.run_dir / "validation_scores.parquet",
            staging / "validation_scores.parquet",
        )
        threshold_payload = _threshold_rule_payload(threshold_rule)
        derived_scores = source_scores.with_columns(
            *(
                pl.lit(value).alias(name)
                for name, value in threshold_payload.items()
            ),
            pl.Series("is_alert", apply_alert_threshold(scores, threshold_rule)),
            pl.lit(run_id).alias("run_id"),
        )
        derived_scores.write_parquet(staging / "scores.parquet", compression="zstd")
        alerts_frame = derived_scores.filter(pl.col("is_alert")).select(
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
        )
        alerts_frame.write_parquet(staging / "alerts.parquet", compression="zstd")
        alert_edges = tuple(
            AlertEdge(
                event_id=str(row["event_id"]),
                timestamp=int(row["timestamp"]),
                source=str(row["source"]),
                destination=str(row["destination"]),
                score=float(row["anomaly_score"]),
                threshold=float(row["threshold"]),
                threshold_semantics=cast(
                    Literal["inclusive", "strict"],
                    str(row["threshold_semantics"]),
                ),
            )
            for row in alerts_frame.iter_rows(named=True)
        )
        paths = build_paths(alert_edges, config.path)
        (staging / "paths.json").write_text(
            json.dumps([_path_payload(path) for path in paths], indent=2),
            encoding="utf-8",
        )
        (staging / "event_metrics.json").write_text(
            json.dumps(asdict(event_metrics), indent=2),
            encoding="utf-8",
        )
        (staging / "path_metrics.json").write_text(
            json.dumps(asdict(compute_path_metrics(tuple(paths), ())), indent=2),
            encoding="utf-8",
        )
        for name in ("environment.json", "memory.json"):
            shutil.copy2(source.run_dir / name, staging / name)
        timing = json.loads((source.run_dir / "timing.json").read_text())
        timing["shared_scoring_run_id"] = source.run_id
        (staging / "timing.json").write_text(
            json.dumps(timing, indent=2),
            encoding="utf-8",
        )
        (staging / "config.yaml").write_text(
            yaml.safe_dump(config.model_dump(mode="json"), sort_keys=True),
            encoding="utf-8",
        )
        source_manifest = json.loads((source.run_dir / "manifest.json").read_text())
        manifest_data = {
            "run_id": run_id,
            "model_name": source.model_name,
            "dataset_name": config.dataset.name,
            "dataset_hash": dataset_hash,
            "source_hashes": dataset_manifest["source_hashes"],
            "split_event_id_hashes": dataset_manifest["event_id_hashes"],
            "split_event_counts": dataset_manifest["split_counts"],
            "labelled_event_count": dataset_manifest["labelled_event_count"],
            "redteam_label_rows": dataset_manifest["redteam_label_rows"],
            "redteam_join": dataset_manifest["redteam_join"],
            "feature_version": config.feature_version,
            "feature_scaling": source_manifest.get("feature_scaling"),
            "feature_mean": source_manifest.get("feature_mean"),
            "feature_std": source_manifest.get("feature_std"),
            **threshold_payload,
            "alert_budget_per_million": alert_budget_per_million,
            "seed": source.seed,
            "git_revision": source_manifest["git_revision"],
            "event_count": derived_scores.height,
            "alert_count": alerts_frame.height,
            "path_count": len(paths),
            "derived_from_run_id": source.run_id,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest_data, indent=2),
            encoding="utf-8",
        )
        artifact_hashes = {
            str(path.relative_to(staging)).replace("\\", "/"): _sha256(path)
            for path in sorted(staging.rglob("*"))
            if path.is_file()
        }
        (staging / "validation.json").write_text(
            json.dumps(
                {"passed": True, "artifact_hashes": artifact_hashes},
                indent=2,
            ),
            encoding="utf-8",
        )
        _publish_run_dir(staging, run_dir)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise

    validation = validate_run(run_dir)
    if not validation.passed:
        raise RuntimeError(f"created derived run failed validation: {validation.errors}")
    return RunManifest(
        run_id=run_id,
        run_dir=run_dir,
        model_name=source.model_name,
        dataset_name=config.dataset.name,
        dataset_hash=dataset_hash,
        seed=source.seed,
        alert_threshold_rule=threshold_rule,
    )


def run_matrix(
    config: AppConfig,
    run_root: Path = Path("artifacts/runs"),
    progress: Callable[[str], None] | None = None,
    run_set_manifest: Path | None = None,
) -> tuple[RunManifest, ...]:
    """Run every configured model, ablation, seed, and alert budget."""

    names = (*config.experiment.models, *config.experiment.ablations)
    budgets = config.experiment.alert_budgets_per_million
    manifests = []
    for name in names:
        for seed in config.experiment.seeds:
            if progress is not None:
                progress(f"Scoring {name} with seed {seed}")
            source = run_experiment(config, name, seed, budgets[0], run_root)
            manifests.append(source)
            manifests.extend(
                _derive_budget_run(config, source, budget, run_root)
                for budget in budgets[1:]
            )
            if progress is not None:
                progress(
                    f"Completed {name} seed {seed} across "
                    f"{len(budgets)} alert budgets"
                )
    completed = tuple(manifests)
    if run_set_manifest is not None:
        write_active_run_set(
            config,
            completed,
            run_set_manifest,
            run_root=run_root,
        )
    return completed
