import json
from pathlib import Path

import polars as pl

from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation import evaluator
from latmove_tgn.evaluation.evaluator import run_experiment
from latmove_tgn.evaluation.run_repository import validate_run


def prepared_config(tmp_path: Path):
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    prepared = config.model_copy(update={"dataset": dataset})
    preprocess_lanl(prepared)
    return prepared


def test_rarity_run_contains_complete_consistent_artifacts(tmp_path: Path) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=100_000,
        run_root=tmp_path / "runs",
    )
    report = validate_run(manifest.run_dir)
    assert report.passed, report.errors
    assert {
        "config.yaml",
        "manifest.json",
        "environment.json",
        "checkpoint",
        "scores.parquet",
        "alerts.parquet",
        "paths.json",
        "event_metrics.json",
        "path_metrics.json",
        "timing.json",
        "memory.json",
        "validation.json",
    } <= {path.name for path in manifest.run_dir.iterdir()}

    scores = pl.read_parquet(manifest.run_dir / "scores.parquet")
    alerts = pl.read_parquet(manifest.run_dir / "alerts.parquet")
    assert scores["event_id"].to_list() == [2, 3, 4, 5]
    assert alerts["event_id"].to_list() == scores.filter(
        pl.col("is_alert")
    )["event_id"].to_list()
    payload = json.loads((manifest.run_dir / "manifest.json").read_text())
    assert payload["dataset_hash"] == manifest.dataset_hash
    assert payload["seed"] == 42


def test_budget_sweep_reuses_one_fitted_score_ranking(
    tmp_path: Path,
    monkeypatch,
) -> None:
    config = prepared_config(tmp_path)
    experiment = config.experiment.model_copy(
        update={
            "models": ("rarity",),
            "ablations": (),
            "seeds": (42,),
            "alert_budgets_per_million": (100_000, 500_000),
        }
    )
    config = config.model_copy(update={"experiment": experiment})
    original = evaluator.create_model
    calls = 0

    def counting_create_model(model_name, seed, app_config):
        nonlocal calls
        calls += 1
        return original(model_name, seed, app_config)

    monkeypatch.setattr(evaluator, "create_model", counting_create_model)

    manifests = evaluator.run_matrix(config, tmp_path / "runs")

    assert calls == 1
    assert len(manifests) == 2
    assert all((manifest.run_dir / "validation_scores.parquet").exists() for manifest in manifests)
