import hashlib
import json
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from latmove_tgn.api.app import create_app
from latmove_tgn.api.repository import ArtifactRepository
from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation.evaluator import run_experiment
from latmove_tgn.reporting.aggregate import build_results


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def client_with_run(tmp_path: Path, alert_budget: int = 100_000):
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
        alert_budget,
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


def test_run_list_uses_published_results_and_validates_their_runs(tmp_path: Path) -> None:
    client, manifest = client_with_run(tmp_path)
    cache = manifest.run_dir.parent
    (cache / "prior-run" / "checkpoint").mkdir(parents=True)
    (cache / f"{manifest.run_id}.staging-test").mkdir()
    runs = client.get("/api/v1/runs")
    assert runs.status_code == 200
    assert [row["run_id"] for row in runs.json()] == [manifest.run_id]

    (manifest.run_dir / "event_metrics.json").unlink()
    with pytest.raises(ValueError, match="invalid run artifact"):
        client.get("/api/v1/runs")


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


def test_repository_refuses_unvalidated_results_at_construction_and_read(
    tmp_path: Path,
) -> None:
    client, manifest = client_with_run(tmp_path)
    repository = client.app.state.repository
    results = repository.results_dir
    comparison_path = results / "tables" / "comparison.csv"
    comparison_path.write_text("tampered", encoding="utf-8")

    with pytest.raises(ValueError, match="invalid results package"):
        ArtifactRepository(manifest.run_dir.parent, results)
    with pytest.raises(ValueError, match="invalid results package"):
        repository.comparison()


def test_create_app_accepts_selected_dashboard_origins(tmp_path: Path) -> None:
    client, _ = client_with_run(tmp_path)
    repository = client.app.state.repository
    app = create_app(
        run_root=repository.run_root,
        results_dir=repository.results_dir,
        dashboard_origins=("http://localhost:3141", "http://127.0.0.1:3141"),
    )
    selected = TestClient(app).options(
        "/api/v1/runs",
        headers={
            "Origin": "http://localhost:3141",
            "Access-Control-Request-Method": "GET",
        },
    )
    default = TestClient(app).options(
        "/api/v1/runs",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert selected.headers["access-control-allow-origin"] == (
        "http://localhost:3141"
    )
    assert "access-control-allow-origin" not in default.headers


def test_create_app_reads_dashboard_origins_from_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = client_with_run(tmp_path)
    repository = client.app.state.repository
    monkeypatch.setenv(
        "LATMOVE_TGN_DASHBOARD_ORIGINS",
        "http://localhost:4123,http://127.0.0.1:4123",
    )

    app = create_app(
        run_root=repository.run_root,
        results_dir=repository.results_dir,
    )
    response = TestClient(app).options(
        "/api/v1/runs",
        headers={
            "Origin": "http://127.0.0.1:4123",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.headers["access-control-allow-origin"] == (
        "http://127.0.0.1:4123"
    )


def test_missing_run_and_empty_window_are_not_server_errors(tmp_path: Path) -> None:
    client, manifest = client_with_run(tmp_path)
    assert client.get("/api/v1/runs/missing/summary").status_code == 404
    empty = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"from_seconds": 1000, "to_seconds": 2000},
    )
    assert empty.status_code == 200
    assert empty.json() == []


def test_event_api_bounds_a_50000_event_replay_after_filters(
    tmp_path: Path,
) -> None:
    client, manifest = client_with_run(tmp_path, alert_budget=1_000_000)
    manifest_path = manifest.run_dir / "manifest.json"
    manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    threshold = float(manifest_payload["threshold"])
    semantics = str(manifest_payload["threshold_semantics"])
    score = threshold if semantics == "inclusive" else min(1.0, threshold + 0.1)
    assert score >= threshold
    assert semantics == "inclusive" or score > threshold
    event_count = 50_000
    scores = pl.DataFrame(
        {
            "event_id": list(range(event_count)),
            "timestamp": list(range(event_count)),
            "source": [f"HOST-{index}" for index in range(event_count)],
            "destination": [
                f"HOST-{index + 1}" for index in range(event_count)
            ],
            "label": [1, 1] + [0] * (event_count - 2),
            "anomaly_score": [score] * event_count,
            "configured_alert_budget_per_million": [1_000_000] * event_count,
            "validation_event_count": [
                manifest_payload["validation_event_count"]
            ]
            * event_count,
            "target_validation_alert_count": [
                manifest_payload["target_validation_alert_count"]
            ]
            * event_count,
            "achieved_validation_alert_count": [
                manifest_payload["achieved_validation_alert_count"]
            ]
            * event_count,
            "achieved_validation_alerts_per_million": [
                manifest_payload["achieved_validation_alerts_per_million"]
            ]
            * event_count,
            "threshold": [threshold] * event_count,
            "threshold_semantics": [semantics] * event_count,
            "is_alert": [True] * event_count,
            "model_name": [manifest_payload["model_name"]] * event_count,
            "model_version": [manifest_payload["git_revision"]] * event_count,
            "run_id": [manifest.run_id] * event_count,
        }
    )
    scores_path = manifest.run_dir / "scores.parquet"
    alerts_path = manifest.run_dir / "alerts.parquet"
    scores.write_parquet(scores_path)
    scores.drop("label", "is_alert").write_parquet(alerts_path)
    paths_path = manifest.run_dir / "paths.json"
    paths_path.write_text(
        json.dumps(
            [
                {
                    "path_id": "path-bounded",
                    "event_ids": ["10", "11"],
                    "nodes": ["HOST-10", "HOST-11", "HOST-12"],
                    "score": score,
                    "aggregation": "geometric_mean",
                    "edges": [
                        {
                            "event_id": "10",
                            "timestamp": 10,
                            "source": "HOST-10",
                            "destination": "HOST-11",
                            "score": score,
                            "threshold": threshold,
                            "threshold_semantics": semantics,
                        },
                        {
                            "event_id": "11",
                            "timestamp": 11,
                            "source": "HOST-11",
                            "destination": "HOST-12",
                            "score": score,
                            "threshold": threshold,
                            "threshold_semantics": semantics,
                        },
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    manifest_payload["event_count"] = event_count
    manifest_payload["alert_count"] = event_count
    manifest_payload["path_count"] = 1
    manifest_path.write_text(json.dumps(manifest_payload), encoding="utf-8")
    validation_path = manifest.run_dir / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    for artifact in (scores_path, alerts_path, paths_path, manifest_path):
        validation["artifact_hashes"][artifact.relative_to(manifest.run_dir).as_posix()] = (
            sha256(artifact)
        )
    validation_path.write_text(json.dumps(validation), encoding="utf-8")

    default_response = client.get(f"/api/v1/runs/{manifest.run_id}/events")
    alert_response = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"alerts_only": True, "limit": 2_000},
    )
    filtered_response = client.get(
        f"/api/v1/runs/{manifest.run_id}/events",
        params={"from_seconds": 49_990, "to_seconds": 50_000, "limit": 5},
    )
    excessive = client.get(
        f"/api/v1/runs/{manifest.run_id}/events", params={"limit": 5_001}
    )

    assert default_response.status_code == 200
    assert len(default_response.json()) == 2_000
    assert alert_response.status_code == 200
    assert len(alert_response.json()) == 2_000
    fetched_ids = {event["event_id"] for event in alert_response.json()}
    assert {"10", "11"} <= fetched_ids
    assert [event["event_id"] for event in filtered_response.json()] == [
        "49990",
        "49991",
        "49992",
        "49993",
        "49994",
    ]
    assert excessive.status_code == 422


def test_runtime_reports_training_device(tmp_path: Path) -> None:
    client, _ = client_with_run(tmp_path)
    payload = client.get("/api/v1/runtime").json()
    assert payload["device"] in {"cpu", "cuda"}
    assert isinstance(payload["cuda_available"], bool)


def test_event_stream_emits_saved_events_then_completes(tmp_path: Path) -> None:
    client, manifest = client_with_run(tmp_path)
    with client.stream(
        "GET",
        f"/api/v1/runs/{manifest.run_id}/stream",
        params={"limit": 5},
    ) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        body = "".join(response.iter_text())
    assert "data: " in body
    assert "event: done" in body
    assert '"complete": true' in body


def test_demo_attack_is_detected_by_rarity(tmp_path: Path) -> None:
    client, _ = client_with_run(tmp_path)
    client.post("/api/v1/demo/reset")
    client.post("/api/v1/demo/attack")
    latest = []
    for _ in range(3):
        latest.append(client.post("/api/v1/demo/tick").json()["latest"])
    assert all(event["is_attack"] and event["is_alert"] for event in latest)
    state = client.get("/api/v1/demo/state").json()
    assert state["detected"] is True
    assert state["metrics"]["recall"] == 1.0


def client_with_scenario_run(tmp_path: Path):
    run_id = "star_tgn-s42-holdWMI-b50000-test123456"
    run_dir = tmp_path / "scenario-runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "dataset": "authchain",
                "scenario_digest": "abc123",
                "model_name": "star_tgn",
                "seed": 42,
                "held_out_technique": "WMI",
                "alert_budget_per_million": 50000,
                "has_risk_trail": True,
                "test_event_count": 2,
                "test_path_count": 1,
                "alert_count": 1,
                "path_count": 0,
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "result.json").write_text(
        json.dumps({"run_id": run_id, "model_name": "star_tgn", "seed": 42}),
        encoding="utf-8",
    )
    (run_dir / "risk_trail.json").write_text(
        json.dumps(
            {
                "supported": True,
                "events": [
                    {
                        "event_id": "ac-0000001",
                        "timestamp": 147601,
                        "source": "WS-001",
                        "destination": "SRV-01",
                        "score": 0.9,
                        "source_risk": 0.0,
                        "destination_risk": 0.0,
                        "novelty": 1.0,
                    },
                    {
                        "event_id": "ac-0000002",
                        "timestamp": 147700,
                        "source": "SRV-01",
                        "destination": "DC-01",
                        "score": 0.95,
                        "source_risk": 0.0,
                        "destination_risk": 0.8,
                        "novelty": 1.0,
                    },
                ],
                "hosts": {"DC-01": {"risk": 0.8, "updated_at": 147700}},
            }
        ),
        encoding="utf-8",
    )
    scenario_results = tmp_path / "scenario-results"
    scenario_results.mkdir()
    (scenario_results / "metrics.csv").write_text(
        "run_id,model_name,unseen_technique_recall\n"
        f"{run_id},star_tgn,0.5\n",
        encoding="utf-8",
    )
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    config = config.model_copy(update={"dataset": dataset})
    preprocess_lanl(config)
    run_root = tmp_path / "runs"
    run_experiment(config, "rarity", 42, 100_000, run_root)
    results = tmp_path / "results"
    build_results(run_root, results)
    app = create_app(
        run_root=run_root,
        results_dir=results,
        scenario_run_root=tmp_path / "scenario-runs",
        scenario_results_dir=scenario_results,
    )
    return TestClient(app), run_id


def test_scenario_runs_result_and_risk_trail_follow_contract(
    tmp_path: Path,
) -> None:
    client, run_id = client_with_scenario_run(tmp_path)
    runs = client.get("/api/v1/scenario/runs")
    assert runs.status_code == 200
    assert runs.json()[0]["run_id"] == run_id
    assert runs.json()[0]["held_out_technique"] == "WMI"
    assert runs.json()[0]["has_risk_trail"] is True
    result = client.get(f"/api/v1/scenario/runs/{run_id}/result")
    assert result.status_code == 200
    assert result.json()["model_name"] == "star_tgn"
    trail = client.get(f"/api/v1/scenario/runs/{run_id}/risk-trail")
    assert trail.status_code == 200
    payload = trail.json()
    assert payload["supported"] is True
    assert [event["event_id"] for event in payload["events"]] == [
        "ac-0000001",
        "ac-0000002",
    ]
    assert payload["hosts"]["DC-01"]["risk"] == 0.8
    summary = client.get(
        "/api/v1/scenario/summary", params={"name": "metrics.csv"}
    )
    assert summary.status_code == 200
    assert summary.json()[0]["run_id"] == run_id


def test_scenario_api_missing_artifacts_are_not_server_errors(
    tmp_path: Path,
) -> None:
    client, _ = client_with_scenario_run(tmp_path)
    assert client.get("/api/v1/scenario/runs/missing/result").status_code == 404
    assert client.get("/api/v1/scenario/runs/missing/risk-trail").status_code == 404
    assert (
        client.get("/api/v1/scenario/summary", params={"name": "absent.csv"}).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/scenario/summary", params={"name": "../manifest.json"}
        ).status_code
        == 400
    )
