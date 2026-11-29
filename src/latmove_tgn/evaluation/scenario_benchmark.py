"""Held-out-technique benchmark over controlled AuthChain scenarios."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from latmove_tgn.config import AppConfig
from latmove_tgn.contracts import AlertEdge, EventBatch, SuspiciousPath
from latmove_tgn.datasets.scenario_adapter import (
    ScenarioAdapter,
    temporal_leave_one_technique_out,
)
from latmove_tgn.datasets.scenario_pipeline import (
    prepare_scenario_data,
    scenario_event_ids,
)
from latmove_tgn.evaluation.evaluator import execute_protocol
from latmove_tgn.evaluation.path_metrics import PathMetrics, compute_path_metrics
from latmove_tgn.evaluation.thresholds import apply_alert_threshold
from latmove_tgn.models.base import EventScorer, ModelBatch
from latmove_tgn.models.registry import create_model
from latmove_tgn.paths.builder import build_paths


@dataclass(frozen=True, slots=True)
class ScenarioRunResult:
    run_id: str
    model_name: str
    seed: int
    held_out_technique: str
    alert_budget_per_million: int
    threshold: float
    test_event_count: int
    test_path_count: int
    alert_count: int
    path_count: int
    average_precision: float
    precision: float
    recall: float
    f1: float
    false_alerts_per_million: float
    scenario_detection_rate: float | None
    true_edge_coverage: float | None
    exact_path_recovery: float | None
    unseen_technique_recall: float | None
    first_alert_delay_seconds: float | None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_horizons(scenario_path: Path) -> tuple[int, int]:
    """Read the train/validation cut-offs recorded by the AuthChain generator."""

    manifest_path = scenario_path.parent / "authchain_manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"AuthChain manifest must be a mapping: {manifest_path}")
    return int(payload["train_end"]), int(payload["validation_end"])


def _run_id(
    model_name: str,
    seed: int,
    held_out_technique: str,
    alert_budget_per_million: int,
    scenario_digest: str,
    standardize_features: bool,
) -> str:
    payload = {
        "dataset": "authchain",
        "scenario_digest": scenario_digest,
        "model": model_name,
        "seed": seed,
        "held_out_technique": held_out_technique,
        "alert_budget": alert_budget_per_million,
        "standardize_features": standardize_features,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return (
        f"{model_name}-s{seed}-hold{held_out_technique}"
        f"-b{alert_budget_per_million}-{digest[:10]}"
    )


def _path_payload(path: SuspiciousPath) -> dict[str, object]:
    return {
        "path_id": path.path_id,
        "event_ids": list(path.event_ids),
        "nodes": list(path.nodes),
        "score": path.score,
        "aggregation": path.aggregation,
    }


def _without_labels(batches: Sequence[ModelBatch]) -> tuple[ModelBatch, ...]:
    """Strip labels from model-facing batches (mirrors the evaluator)."""

    return tuple(
        ModelBatch(
            EventBatch(
                tuple(replace(event, label=0) for event in batch.events.events)
            ),
            batch.features.copy(),
        )
        for batch in batches
    )


def collect_risk_trail(
    scorer: EventScorer,
    context_batches: Sequence[ModelBatch],
    test_batches: Sequence[ModelBatch],
    event_ids: dict[str, int],
) -> dict[str, object]:
    """Replay test batches capturing the scorer's past-only risk signal.

    Scorers exposing ``event_risk`` (currently STAR-TGN) contribute one row
    per test event plus a final per-host taint snapshot. Every other scorer
    yields ``supported: False`` so the dashboard can explain the absence
    instead of drawing an inferred trail.
    """

    probe = getattr(scorer, "event_risk", None)
    if not callable(probe):
        return {"supported": False, "events": [], "hosts": {}}
    index_to_event = {index: name for name, index in event_ids.items()}
    clean_context = _without_labels(context_batches)
    clean_test = _without_labels(test_batches)
    scorer.reset_state()
    for batch in clean_context:
        scorer.observe(batch)
    rows: list[dict[str, object]] = []
    for batch in clean_test:
        risks = np.asarray(probe(batch), dtype=np.float64)
        scores = np.asarray(scorer.score_before_observe(batch), dtype=np.float64)
        for event, score, risk_row in zip(
            batch.events.events,
            scores,
            risks,
            strict=True,
        ):
            source_risk, destination_risk, novelty = (float(v) for v in risk_row)
            rows.append(
                {
                    "event_id": index_to_event[event.event_id],
                    "timestamp": event.timestamp,
                    "source": event.source_host,
                    "destination": event.destination_host,
                    "score": float(score),
                    "source_risk": source_risk,
                    "destination_risk": destination_risk,
                    "novelty": novelty,
                }
            )
        scorer.observe(batch)
    host_probe = getattr(scorer, "host_risk", None)
    hosts = dict(host_probe()) if callable(host_probe) else {}
    return {"supported": True, "events": rows, "hosts": hosts}


def run_scenario_experiment(
    config: AppConfig,
    model_name: str,
    seed: int,
    held_out_technique: str,
    known_techniques: tuple[str, ...],
    alert_budget_per_million: int,
    run_root: Path = Path("artifacts/scenario-runs"),
    standardize_features: bool = True,
) -> ScenarioRunResult:
    """Fit on known techniques, then score the held-out technique as future data."""

    scenario_path = config.dataset.scenario_path
    scenario_digest = _sha256(scenario_path)
    train_end, validation_end = load_horizons(scenario_path)
    run_id = _run_id(
        model_name,
        seed,
        held_out_technique,
        alert_budget_per_million,
        scenario_digest,
        standardize_features,
    )
    run_dir = run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    events = ScenarioAdapter(scenario_path).events()
    split = temporal_leave_one_technique_out(
        events,
        held_out_technique,
        train_end=train_end,
        validation_end=validation_end,
        known_techniques=known_techniques,
    )
    event_ids = scenario_event_ids(events)
    data = prepare_scenario_data(
        split,
        event_ids,
        standardize_features=standardize_features,
    )
    scorer = create_model(model_name, seed, config)
    protocol = execute_protocol(
        scorer,
        data.train,
        data.validation,
        data.test,
        alert_budget_per_million,
        run_dir / "checkpoint" / f"{model_name}.bin",
    )

    rule = protocol.alert_threshold_rule
    decisions = apply_alert_threshold(protocol.test_scores, rule)
    edges = tuple(
        AlertEdge(
            event_id=str(event_ids[event.event_id]),
            timestamp=event.timestamp,
            source=event.source_host,
            destination=event.destination_host,
            score=float(score),
            threshold=rule.threshold,
            threshold_semantics=rule.threshold_semantics,
        )
        for event, score, is_alert in zip(
            data.test_events,
            protocol.test_scores,
            decisions,
            strict=True,
        )
        if is_alert
    )
    paths = build_paths(edges, config.path)
    path_metrics: PathMetrics = compute_path_metrics(
        tuple(paths),
        data.test_truth,
        held_out_technique,
    )
    event_metrics = protocol.event_metrics
    risk_trail = collect_risk_trail(
        scorer,
        (*data.train, *data.validation),
        data.test,
        event_ids,
    )
    result = ScenarioRunResult(
        run_id=run_id,
        model_name=model_name,
        seed=seed,
        held_out_technique=held_out_technique,
        alert_budget_per_million=alert_budget_per_million,
        threshold=rule.threshold,
        test_event_count=len(data.test_events),
        test_path_count=len(data.test_truth),
        alert_count=len(edges),
        path_count=len(paths),
        average_precision=event_metrics.average_precision,
        precision=event_metrics.precision,
        recall=event_metrics.recall,
        f1=event_metrics.f1,
        false_alerts_per_million=event_metrics.false_alerts_per_million,
        scenario_detection_rate=path_metrics.scenario_detection_rate,
        true_edge_coverage=path_metrics.true_edge_coverage,
        exact_path_recovery=path_metrics.exact_path_recovery,
        unseen_technique_recall=path_metrics.unseen_technique_recall,
        first_alert_delay_seconds=path_metrics.first_alert_delay_seconds,
    )

    (run_dir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "dataset": "authchain",
                "scenario_path": str(scenario_path),
                "scenario_digest": scenario_digest,
                "train_end": train_end,
                "validation_end": validation_end,
                "known_techniques": list(known_techniques),
                "held_out_technique": held_out_technique,
                "model_name": model_name,
                "seed": seed,
                "alert_budget_per_million": alert_budget_per_million,
                "alert_threshold_rule": asdict(rule),
                "train_event_count": len(split.train),
                "validation_event_count": len(split.validation),
                "test_event_count": len(split.test),
                "standardize_features": standardize_features,
                "has_risk_trail": bool(risk_trail["supported"]),
                "test_path_count": len(data.test_truth),
                "alert_count": len(edges),
                "path_count": len(paths),
                "feature_mean": list(data.feature_mean),
                "feature_std": list(data.feature_std),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (run_dir / "event_metrics.json").write_text(
        json.dumps(asdict(event_metrics), indent=2),
        encoding="utf-8",
    )
    (run_dir / "path_metrics.json").write_text(
        json.dumps(asdict(path_metrics), indent=2),
        encoding="utf-8",
    )
    (run_dir / "paths.json").write_text(
        json.dumps([_path_payload(path) for path in paths], indent=2),
        encoding="utf-8",
    )
    (run_dir / "risk_trail.json").write_text(
        json.dumps(risk_trail, indent=2),
        encoding="utf-8",
    )
    (run_dir / "result.json").write_text(
        json.dumps(asdict(result), indent=2),
        encoding="utf-8",
    )
    return result


def run_scenario_matrix(
    config: AppConfig,
    models: tuple[str, ...],
    seeds: tuple[int, ...],
    held_out_techniques: tuple[str, ...],
    known_techniques: tuple[str, ...],
    alert_budgets_per_million: tuple[int, ...],
    run_root: Path = Path("artifacts/scenario-runs"),
    progress: object | None = None,
    standardize_features: bool = True,
) -> list[ScenarioRunResult]:
    """Run every model, seed, held-out technique, and alert budget combination."""

    results: list[ScenarioRunResult] = []
    for held_out in held_out_techniques:
        for model_name in models:
            for seed in seeds:
                for budget in alert_budgets_per_million:
                    result = run_scenario_experiment(
                        config,
                        model_name,
                        seed,
                        held_out,
                        known_techniques,
                        budget,
                        run_root,
                        standardize_features=standardize_features,
                    )
                    results.append(result)
                    if callable(progress):
                        progress(result.run_id)
    return results


def collect_results(
    run_root: Path = Path("artifacts/scenario-runs"),
    standardize_features: bool | None = True,
) -> list[ScenarioRunResult]:
    """Rebuild a summary from run artifacts so interrupted matrices can resume."""

    results: list[ScenarioRunResult] = []
    for result_path in sorted(run_root.glob("*/result.json")):
        manifest_path = result_path.parent / "manifest.json"
        if not manifest_path.exists():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            standardize_features is not None
            and manifest.get("standardize_features") != standardize_features
        ):
            continue
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        results.append(ScenarioRunResult(**payload))
    return results


def write_summary(results: list[ScenarioRunResult], path: Path) -> None:
    """Write one flat CSV row per scenario run."""

    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(asdict(results[0]).keys()) if results else []
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            writer.writerow(asdict(result))
