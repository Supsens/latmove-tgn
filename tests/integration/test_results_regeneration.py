import csv
import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation.evaluator import run_experiment, run_matrix
from latmove_tgn.evaluation.run_set import (
    load_active_run_set,
    write_active_run_set,
)
from latmove_tgn.reporting.aggregate import build_results
from latmove_tgn.reporting.validate import validate_results


def rehash_run_artifact(run_dir: Path, artifact: Path) -> None:
    validation_path = run_dir / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    relative = artifact.relative_to(run_dir).as_posix()
    validation["artifact_hashes"][relative] = hashlib.sha256(
        artifact.read_bytes()
    ).hexdigest()
    validation_path.write_text(json.dumps(validation), encoding="utf-8")


def make_runs(tmp_path: Path, bootstrap_samples: int | None = None) -> Path:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    experiment = config.experiment
    if bootstrap_samples is not None:
        experiment = experiment.model_copy(
            update={"bootstrap_samples": bootstrap_samples}
        )
    config = config.model_copy(update={"dataset": dataset, "experiment": experiment})
    preprocess_lanl(config)
    run_root = tmp_path / "runs"
    for seed in (42, 43, 44):
        run_experiment(
            config,
            "rarity",
            seed,
            100_000,
            run_root,
        )
    return run_root


def logical_manifest(output: Path) -> dict[str, object]:
    manifest = json.loads((output / "manifest.json").read_text())
    manifest.pop("generated_at_utc", None)
    return manifest


def test_deleted_results_regenerate_with_identical_logical_manifest(
    tmp_path: Path,
) -> None:
    run_root = make_runs(tmp_path)
    output = tmp_path / "results"
    build_results(run_root, output)
    first = logical_manifest(output)
    assert validate_results(output).passed
    shutil.rmtree(output)
    build_results(run_root, output)
    second = logical_manifest(output)
    assert validate_results(output).passed
    assert first == second
    assert (output / "tables" / "comparison.csv").exists()
    assert (output / "tables" / "comparison.md").exists()
    assert (output / "tables" / "comparison.tex").exists()
    assert (output / "tables" / "paper_comparison.csv").exists()
    assert (output / "tables" / "paper_comparison.md").exists()
    assert (output / "tables" / "paper_comparison.tex").exists()
    assert (output / "figures" / "model_comparison.png").exists()
    assert (output / "figures" / "model_comparison.pdf").exists()
    assert (output / "figures" / "precision_recall.png").exists()
    assert (output / "figures" / "precision_recall.pdf").exists()
    with (output / "dataset_statistics.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        statistics = next(csv.DictReader(handle))
    assert statistics["train_event_count"] == "1"
    assert statistics["validation_event_count"] == "1"
    assert statistics["test_event_count"] == "4"
    assert statistics["labelled_event_count"] == "2"
    assert len(statistics["auth_sha256"]) == 64
    assert len(statistics["redteam_sha256"]) == 64
    with (output / "per_seed" / "metrics.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        per_seed = list(csv.DictReader(handle))
    assert {row["configured_alert_budget_per_million"] for row in per_seed} == {
        "100000"
    }
    assert {row["target_validation_alert_count"] for row in per_seed} == {"0"}
    assert {row["achieved_validation_alert_count"] for row in per_seed} == {"0"}
    assert {row["threshold_semantics"] for row in per_seed} == {"strict"}
    assert {row["detection_delay_seconds"] for row in per_seed} == {""}
    with (output / "tables" / "comparison.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        comparison = next(csv.DictReader(handle))
    assert comparison["configured_alert_budget_per_million"] == "100000"
    assert comparison["target_validation_alert_count"] == "0"
    assert comparison["detection_delay_observed_count"] == "0"
    assert comparison["detection_delay_mean"] == ""


def test_results_manifest_records_configured_bootstrap_samples(tmp_path: Path) -> None:
    run_root = make_runs(tmp_path, bootstrap_samples=17)
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    experiment = config.experiment.model_copy(update={"bootstrap_samples": 17})
    config = config.model_copy(update={"dataset": dataset, "experiment": experiment})

    manifest = build_results(run_root, tmp_path / "results", config=config)

    assert manifest["bootstrap_samples"] == 17


def test_results_build_infers_and_uses_persisted_bootstrap_samples(
    tmp_path: Path,
) -> None:
    run_root = make_runs(tmp_path, bootstrap_samples=1)
    for f1, run_dir in zip(
        (0.0, 0.5, 1.0),
        sorted(path for path in run_root.iterdir() if path.is_dir()),
        strict=True,
    ):
        metrics_path = run_dir / "event_metrics.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        metrics["f1"] = f1
        metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        rehash_run_artifact(run_dir, metrics_path)

    manifest = build_results(run_root, tmp_path / "results")
    with (tmp_path / "results" / "tables" / "comparison.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        comparison = next(csv.DictReader(handle))

    assert manifest["bootstrap_samples"] == 1
    assert comparison["f1_ci_low"] == comparison["f1_ci_high"]


def test_results_build_rejects_disagreeing_persisted_run_configs(
    tmp_path: Path,
) -> None:
    run_root = make_runs(tmp_path)
    run_dir = next(path for path in run_root.iterdir() if path.is_dir())
    config_path = run_dir / "config.yaml"
    serialized = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert isinstance(serialized, dict)
    serialized["experiment"]["bootstrap_samples"] = 201
    config_path.write_text(yaml.safe_dump(serialized), encoding="utf-8")
    rehash_run_artifact(run_dir, config_path)

    with pytest.raises(ValueError, match="configuration"):
        build_results(run_root, tmp_path / "results")


def test_invalid_run_cannot_publish_results(tmp_path: Path) -> None:
    run_root = make_runs(tmp_path)
    run_dir = next(run_root.iterdir())
    metrics_path = run_dir / "event_metrics.json"
    metrics_path.write_text('{"f1": 999}', encoding="utf-8")
    output = tmp_path / "invalid-results"
    try:
        build_results(run_root, output)
    except ValueError as error:
        assert "invalid run" in str(error)
    else:
        raise AssertionError("corrupt run unexpectedly produced results")
    assert not output.exists()


def test_results_build_uses_only_the_explicit_run_set(tmp_path: Path) -> None:
    run_root = make_runs(tmp_path)
    expected = sorted(path.name for path in run_root.iterdir() if path.is_dir())
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    config = config.model_copy(update={"dataset": dataset})
    stale = run_experiment(config, "rarity", 99, 100_000, run_root)

    output = tmp_path / "selected-results"
    manifest = build_results(
        run_root,
        output,
        expected_run_ids=tuple(expected),
    )

    assert stale.run_id not in manifest["source_run_ids"]
    assert manifest["source_run_ids"] == expected


def test_results_build_rejects_a_missing_explicit_run(tmp_path: Path) -> None:
    run_root = make_runs(tmp_path)
    expected = tuple(path.name for path in run_root.iterdir() if path.is_dir())
    output = tmp_path / "missing-results"

    try:
        build_results(
            run_root,
            output,
            expected_run_ids=(*expected, "missing-run"),
        )
    except ValueError as error:
        assert "missing-run" in str(error)
    else:
        raise AssertionError("missing explicit run unexpectedly produced results")
    assert not output.exists()


def matrix_config(tmp_path: Path):
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    experiment = config.experiment.model_copy(
        update={
            "models": ("rarity",),
            "ablations": (),
            "seeds": (42,),
            "alert_budgets_per_million": (100_000, 500_000),
        }
    )
    return config.model_copy(update={"dataset": dataset, "experiment": experiment})


def completed_matrix(tmp_path: Path):
    config = matrix_config(tmp_path)
    preprocess_lanl(config)
    run_root = tmp_path / "runs"
    runs = run_matrix(config, run_root)
    return run_root, runs, config


def active_run_set(tmp_path: Path) -> tuple[Path, Path, object]:
    run_root, runs, config = completed_matrix(tmp_path)
    path = run_root / "dev-active-run-set.json"
    write_active_run_set(config, runs, path)
    return run_root, path, config


def test_active_run_set_binds_a_complete_matrix_to_config_and_dataset(
    tmp_path: Path,
) -> None:
    _, path, config = active_run_set(tmp_path)

    payload = load_active_run_set(config, path)

    assert payload["schema_version"] == 1
    assert payload["expected_models"] == ["rarity"]
    assert payload["expected_seeds"] == [42]
    assert payload["expected_alert_budgets_per_million"] == [100_000, 500_000]
    assert len(payload["expected_run_ids"]) == 2
    assert len(payload["config_fingerprint"]) == 64
    assert len(payload["dataset_hash"]) == 64


def test_results_build_rejects_duplicate_or_partial_active_matrix(
    tmp_path: Path,
) -> None:
    run_root, path, config = active_run_set(tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["expected_run_ids"].append(payload["expected_run_ids"][0])
    path.write_text(json.dumps(payload), encoding="utf-8")

    try:
        build_results(
            run_root,
            tmp_path / "duplicate-results",
            config=config,
            run_set_manifest=path,
        )
    except ValueError as error:
        assert "duplicate" in str(error)
    else:
        raise AssertionError("duplicate run id unexpectedly produced results")

    payload["expected_run_ids"] = payload["expected_run_ids"][:1]
    path.write_text(json.dumps(payload), encoding="utf-8")
    try:
        build_results(
            run_root,
            tmp_path / "partial-results",
            config=config,
            run_set_manifest=path,
        )
    except ValueError as error:
        assert "incomplete" in str(error)
    else:
        raise AssertionError("partial matrix unexpectedly produced results")


def test_results_build_rejects_mismatched_active_run_set_config(tmp_path: Path) -> None:
    run_root, path, config = active_run_set(tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["config_fingerprint"] = "0" * 64
    path.write_text(json.dumps(payload), encoding="utf-8")

    try:
        build_results(
            run_root,
            tmp_path / "mismatched-results",
            config=config,
            run_set_manifest=path,
        )
    except ValueError as error:
        assert "configuration" in str(error)
    else:
        raise AssertionError("config mismatch unexpectedly produced results")


def test_active_run_set_rejects_run_outside_its_root_before_publication(
    tmp_path: Path,
) -> None:
    run_root, runs, config = completed_matrix(tmp_path)
    moved_run_root = tmp_path / "other-runs"
    moved_run_root.mkdir()
    moved_run = moved_run_root / runs[1].run_id
    shutil.move(str(runs[1].run_dir), moved_run)
    mixed_root_runs = (*runs[:1], replace(runs[1], run_dir=moved_run))
    path = run_root / "dev-active-run-set.json"

    try:
        write_active_run_set(config, mixed_root_runs, path)
    except ValueError as error:
        assert "direct child" in str(error)
    else:
        raise AssertionError("mixed-root run set unexpectedly published")
    assert not path.exists()


def test_active_run_set_rejects_mismatched_run_config_before_publication(
    tmp_path: Path,
) -> None:
    run_root, runs, config = completed_matrix(tmp_path)
    config_path = runs[0].run_dir / "config.yaml"
    serialized_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert isinstance(serialized_config, dict)
    serialized_config["feature_version"] = "mismatched-config"
    config_path.write_text(yaml.safe_dump(serialized_config), encoding="utf-8")
    path = run_root / "dev-active-run-set.json"

    try:
        write_active_run_set(config, runs, path)
    except ValueError as error:
        assert "configuration fingerprint" in str(error)
    else:
        raise AssertionError("config-mismatched run set unexpectedly published")
    assert not path.exists()
