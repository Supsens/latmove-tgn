import hashlib
import json
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from latmove_tgn.api.app import create_app
from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation.evaluator import run_experiment
from latmove_tgn.reporting.aggregate import build_results


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def client_with_run(tmp_path: Path):
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    config = config.model_copy(update={"dataset": dataset})
    preprocess_lanl(config)
    run_root = tmp_path / "runs"
    manifest = run_experiment(
        config,
        "rarity",
        42,
        100_000,
        run_root,
    )
    results = tmp_path / "results"
    build_results(run_root, results)
    app = create_app(run_root=run_root, results_dir=results)
    return TestClient(app), manifest


def test_api_lists_runs_and_preserves_artifacts(tmp_path: Path) -> None:
    client, manifest = client_with_run(tmp_path)
    tracked = [
        path
        for path in manifest.run_dir.rglob("*")
        if path.is_file()
    ]
    before = {path: (path.stat().st_mtime_ns, sha256(path)) for path in tracked}
    assert client.get("/health").json() == {"status": "ok"}
    runs = client.get("/api/v1/runs")
    assert runs.status_code == 200
    assert runs.json()[0]["run_id"] == manifest.run_id
    summary = client.get(f"/api/v1/runs/{manifest.run_id}/summary")
    assert summary.status_code == 200
    assert summary.json()["model_name"] == "rarity"
    assert summary.json()["configured_alert_budget_per_million"] == 100_000
    assert summary.json()["target_validation_alert_count"] == 0
    assert summary.json()["achieved_validation_alert_count"] == 0
    assert summary.json()["achieved_validation_alerts_per_million"] == 0.0
    assert summary.json()["threshold_semantics"] == "strict"
    after = {path: (path.stat().st_mtime_ns, sha256(path)) for path in tracked}
    assert before == after


def test_event_window_is_half_open_and_scores_are_consistent(
    tmp_path: Path,
) -> None:
    client, manifest = client_with_run(tmp_path)
    response = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"from_seconds": 20, "to_seconds": 30},
    )
    assert response.status_code == 200
    events = response.json()
    assert [event["timestamp_seconds"] for event in events] == [20, 20]
    assert all(0.0 <= event["anomaly_score"] <= 1.0 for event in events)
    assert all(event["threshold_semantics"] == "strict" for event in events)
    assert all(
        event["is_alert"]
        == (
            event["anomaly_score"] >= event["threshold"]
            if event["threshold_semantics"] == "inclusive"
            else event["anomaly_score"] > event["threshold"]
        )
        for event in events
    )
    empty = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"from_seconds": 21, "to_seconds": 30},
    )
    assert empty.json() == []
    invalid = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"from_seconds": 30, "to_seconds": 20},
    )
    assert invalid.status_code == 400


def test_api_rejects_runs_with_divergent_manifest_and_event_rules(
    tmp_path: Path,
) -> None:
    client, manifest = client_with_run(tmp_path)
    scores_path = manifest.run_dir / "scores.parquet"
    scores = pl.read_parquet(scores_path).with_columns(
        (pl.col("target_validation_alert_count") + 1).alias(
            "target_validation_alert_count"
        )
    )
    scores.write_parquet(scores_path)
    validation_path = manifest.run_dir / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["artifact_hashes"]["scores.parquet"] = sha256(scores_path)
    validation_path.write_text(json.dumps(validation), encoding="utf-8")

    with pytest.raises(ValueError, match="invalid run artifact"):
        client.get(f"/api/v1/runs/{manifest.run_id}/summary")
    with pytest.raises(ValueError, match="invalid run artifact"):
        client.get(f"/api/v1/runs/{manifest.run_id}/events")


def test_paths_and_results_comparison_follow_contract(tmp_path: Path) -> None:
    client, manifest = client_with_run(tmp_path)
    paths_response = client.get(f"/api/v1/runs/{manifest.run_id}/paths")
    assert paths_response.status_code == 200
    for path in paths_response.json():
        for current, following in zip(
            path["edges"], path["edges"][1:], strict=False
        ):
            assert current["destination"] == following["source"]
            assert current["timestamp_seconds"] < following["timestamp_seconds"]
    comparison = client.get("/api/v1/results/comparison")
    assert comparison.status_code == 200
    assert comparison.json()[0]["model_name"] == "rarity"


def test_missing_run_and_empty_window_are_not_server_errors(tmp_path: Path) -> None:
    client, manifest = client_with_run(tmp_path)
    assert client.get("/api/v1/runs/missing/summary").status_code == 404
    empty = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"from_seconds": 1000, "to_seconds": 2000},
    )
    assert empty.status_code == 200
    assert empty.json() == []
