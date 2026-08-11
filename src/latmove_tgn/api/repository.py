"""Read-only repository over validated, immutable experiment artifacts."""

import csv
import json
from pathlib import Path
from typing import Literal, cast

import polars as pl

from latmove_tgn.api.schemas import (
    EventRecord,
    PathEdgeRecord,
    PathRecord,
    RunInfo,
    RunSummary,
)
from latmove_tgn.evaluation.run_repository import validate_run
from latmove_tgn.reporting.validate import validate_results


def _json_object(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path}")
    return cast(dict[str, object], value)


def _int(value: object, name: str) -> int:
    if not isinstance(value, (int, str)):
        raise ValueError(f"{name} must be an integer")
    return int(value)


def _float(value: object, name: str) -> float:
    if not isinstance(value, (int, float, str)):
        raise ValueError(f"{name} must be numeric")
    return float(value)


class ArtifactRepository:
    """Expose artifacts without importing trainers or changing files."""

    def __init__(self, run_root: Path, results_dir: Path) -> None:
        self.run_root = run_root.resolve()
        self.results_dir = results_dir.resolve()
        self._require_valid_results()

    def _require_valid_results(self) -> None:
        validation = validate_results(self.results_dir)
        if not validation.passed:
            raise ValueError(f"invalid results package: {validation.errors}")

    def _run_dir(self, run_id: str) -> Path:
        if not run_id or Path(run_id).name != run_id:
            raise FileNotFoundError(run_id)
        candidate = self.run_root / run_id
        if not candidate.is_dir():
            raise FileNotFoundError(run_id)
        validation = validate_run(candidate)
        if not validation.passed:
            raise ValueError(f"invalid run artifact: {run_id}")
        return candidate

    @staticmethod
    def _run_info(manifest: dict[str, object]) -> RunInfo:
        return RunInfo(
            run_id=str(manifest["run_id"]),
            dataset_name=str(manifest["dataset_name"]),
            dataset_hash=str(manifest["dataset_hash"]),
            model_name=str(manifest["model_name"]),
            seed=_int(manifest["seed"], "seed"),
            alert_budget_per_million=_int(
                manifest["alert_budget_per_million"], "alert_budget_per_million"
            ),
            configured_alert_budget_per_million=_int(
                manifest["configured_alert_budget_per_million"],
                "configured_alert_budget_per_million",
            ),
            validation_event_count=_int(
                manifest["validation_event_count"], "validation_event_count"
            ),
            target_validation_alert_count=_int(
                manifest["target_validation_alert_count"],
                "target_validation_alert_count",
            ),
            achieved_validation_alert_count=_int(
                manifest["achieved_validation_alert_count"],
                "achieved_validation_alert_count",
            ),
            achieved_validation_alerts_per_million=_float(
                manifest["achieved_validation_alerts_per_million"],
                "achieved_validation_alerts_per_million",
            ),
            threshold_semantics=cast(
                Literal["inclusive", "strict"],
                str(manifest["threshold_semantics"]),
            ),
            event_count=_int(manifest["event_count"], "event_count"),
            alert_count=_int(manifest["alert_count"], "alert_count"),
            path_count=_int(manifest["path_count"], "path_count"),
        )

    def list_runs(self) -> list[RunInfo]:
        if not self.run_root.is_dir():
            return []
        runs = []
        for path in sorted(self.run_root.iterdir()):
            if path.is_dir():
                manifest_path = self._run_dir(path.name) / "manifest.json"
                runs.append(self._run_info(_json_object(manifest_path)))
        return runs

    def summary(self, run_id: str) -> RunSummary:
        run_dir = self._run_dir(run_id)
        manifest = _json_object(run_dir / "manifest.json")
        info = self._run_info(manifest)
        return RunSummary(
            **info.model_dump(),
            threshold=_float(manifest["threshold"], "threshold"),
            event_metrics=_json_object(run_dir / "event_metrics.json"),
            path_metrics=_json_object(run_dir / "path_metrics.json"),
            timing=_json_object(run_dir / "timing.json"),
            memory=_json_object(run_dir / "memory.json"),
        )

    def events(
        self,
        run_id: str,
        from_seconds: int | None,
        to_seconds: int | None,
        alerts_only: bool = False,
        limit: int = 2_000,
    ) -> list[EventRecord]:
        run_dir = self._run_dir(run_id)
        frame = pl.read_parquet(run_dir / "scores.parquet").sort(["timestamp", "event_id"])
        if from_seconds is not None:
            frame = frame.filter(pl.col("timestamp") >= from_seconds)
        if to_seconds is not None:
            frame = frame.filter(pl.col("timestamp") < to_seconds)
        if alerts_only:
            frame = frame.filter(pl.col("is_alert"))
        frame = frame.head(limit)
        return [
            EventRecord(
                event_id=str(row["event_id"]),
                timestamp_seconds=int(row["timestamp"]),
                source=str(row["source"]),
                destination=str(row["destination"]),
                label=int(row["label"]),
                anomaly_score=float(row["anomaly_score"]),
                configured_alert_budget_per_million=int(
                    row["configured_alert_budget_per_million"]
                ),
                validation_event_count=int(row["validation_event_count"]),
                target_validation_alert_count=int(
                    row["target_validation_alert_count"]
                ),
                achieved_validation_alert_count=int(
                    row["achieved_validation_alert_count"]
                ),
                achieved_validation_alerts_per_million=float(
                    row["achieved_validation_alerts_per_million"]
                ),
                threshold=float(row["threshold"]),
                threshold_semantics=cast(
                    Literal["inclusive", "strict"],
                    str(row["threshold_semantics"]),
                ),
                is_alert=bool(row["is_alert"]),
            )
            for row in frame.iter_rows(named=True)
        ]

    def paths(self, run_id: str) -> list[PathRecord]:
        run_dir = self._run_dir(run_id)
        payload = json.loads((run_dir / "paths.json").read_text(encoding="utf-8"))
        if not isinstance(payload, list):
            raise ValueError("paths.json must contain a list")
        records = []
        for raw_path in payload:
            if not isinstance(raw_path, dict):
                raise ValueError("path record must be an object")
            path = cast(dict[str, object], raw_path)
            raw_edges = path["edges"]
            if not isinstance(raw_edges, list):
                raise ValueError("path edges must be a list")
            edges = tuple(
                PathEdgeRecord(
                    event_id=str(cast(dict[str, object], edge)["event_id"]),
                    timestamp_seconds=_int(
                        cast(dict[str, object], edge)["timestamp"], "timestamp"
                    ),
                    source=str(cast(dict[str, object], edge)["source"]),
                    destination=str(cast(dict[str, object], edge)["destination"]),
                    anomaly_score=_float(cast(dict[str, object], edge)["score"], "score"),
                    threshold=_float(
                        cast(dict[str, object], edge)["threshold"], "threshold"
                    ),
                    threshold_semantics=cast(
                        Literal["inclusive", "strict"],
                        str(cast(dict[str, object], edge)["threshold_semantics"]),
                    ),
                )
                for edge in raw_edges
            )
            records.append(
                PathRecord(
                    path_id=str(path["path_id"]),
                    event_ids=tuple(str(value) for value in cast(list[object], path["event_ids"])),
                    nodes=tuple(str(value) for value in cast(list[object], path["nodes"])),
                    score=_float(path["score"], "score"),
                    aggregation=str(path["aggregation"]),
                    edges=edges,
                )
            )
        return records

    def comparison(self) -> list[dict[str, str]]:
        self._require_valid_results()
        path = self.results_dir / "tables" / "comparison.csv"
        if not path.is_file():
            raise FileNotFoundError(path)
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
