import hashlib
import json
import shutil
from pathlib import Path

import polars as pl

from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation import evaluator
from latmove_tgn.evaluation.evaluator import run_experiment
from latmove_tgn.evaluation.run_repository import validate_run

RULE_COLUMNS = (
    "threshold",
    "threshold_semantics",
    "configured_alert_budget_per_million",
    "validation_event_count",
    "target_validation_alert_count",
    "achieved_validation_alert_count",
    "achieved_validation_alerts_per_million",
)


def rehash_artifact(run_dir: Path, artifact: Path) -> None:
    validation_path = run_dir / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    relative = artifact.relative_to(run_dir).as_posix()
    validation["artifact_hashes"][relative] = hashlib.sha256(
        artifact.read_bytes()
    ).hexdigest()
    validation_path.write_text(json.dumps(validation), encoding="utf-8")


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
    assert payload["redteam_join"] == {
        "matched_unique_keys": 2,
        "unmatched_unique_keys": 0,
        "ambiguous_unique_keys": 0,
        "ambiguous_auth_rows": 0,
        "labelled_auth_rows": 2,
        "policy": (
            "evaluate only published unique keys with exactly one authentication "
            "match; exclude unmatched in the eligible LogOn horizon and ambiguous keys"
        ),
    }
    assert payload["seed"] == 42
    assert payload["configured_alert_budget_per_million"] == 100_000
    assert payload["target_validation_alert_count"] == 0
    assert payload["achieved_validation_alert_count"] == 0
    assert payload["achieved_validation_alerts_per_million"] == 0.0
    assert payload["threshold"] == 1.0
    assert payload["threshold_semantics"] == "strict"
    assert manifest.alert_threshold_rule.threshold_semantics == "strict"
    assert set(scores["threshold_semantics"].to_list()) == {"strict"}
    assert not scores["is_alert"].any()


def test_run_validation_requires_an_exact_nonempty_recursive_hash_inventory(
    tmp_path: Path,
) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=100_000,
        run_root=tmp_path / "runs",
    )

    missing_hash = tmp_path / "missing-hash"
    shutil.copytree(manifest.run_dir, missing_hash)
    validation_path = missing_hash / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["artifact_hashes"].pop("manifest.json")
    validation_path.write_text(json.dumps(validation), encoding="utf-8")
    assert "unhashed run artifacts: ['manifest.json']" in validate_run(
        missing_hash
    ).errors

    extra_hash = tmp_path / "extra-hash"
    shutil.copytree(manifest.run_dir, extra_hash)
    validation_path = extra_hash / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["artifact_hashes"]["ghost.txt"] = "0" * 64
    validation_path.write_text(json.dumps(validation), encoding="utf-8")
    assert "hash entries without run artifacts: ['ghost.txt']" in validate_run(
        extra_hash
    ).errors

    empty_hash = tmp_path / "empty-hash"
    shutil.copytree(manifest.run_dir, empty_hash)
    validation_path = empty_hash / "validation.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    validation["artifact_hashes"]["config.yaml"] = ""
    validation_path.write_text(json.dumps(validation), encoding="utf-8")
    assert "artifact hash entry is empty or invalid: config.yaml" in validate_run(
        empty_hash
    ).errors

    untracked_file = tmp_path / "untracked-file"
    shutil.copytree(manifest.run_dir, untracked_file)
    (untracked_file / "checkpoint" / "untracked.bin").write_bytes(b"untracked")
    assert (
        "unhashed run artifacts: ['checkpoint/untracked.bin']"
        in validate_run(untracked_file).errors
    )

    tampered = tmp_path / "tampered"
    shutil.copytree(manifest.run_dir, tampered)
    (tampered / "manifest.json").write_text("{}", encoding="utf-8")
    assert "artifact hash mismatch: manifest.json" in validate_run(tampered).errors


def test_run_validation_requires_semantic_redteam_reconciliation(
    tmp_path: Path,
) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=100_000,
        run_root=tmp_path / "runs",
    )
    manifest_path = manifest.run_dir / "manifest.json"

    missing = json.loads(manifest_path.read_text(encoding="utf-8"))
    missing.pop("redteam_join")
    manifest_path.write_text(json.dumps(missing), encoding="utf-8")
    rehash_artifact(manifest.run_dir, manifest_path)
    assert "red-team reconciliation is invalid" in validate_run(
        manifest.run_dir
    ).errors

    false_but_internally_consistent = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )
    false_but_internally_consistent["labelled_event_count"] = 1
    false_but_internally_consistent["redteam_label_rows"] = {
        "raw": 1,
        "unique_keys": 1,
        "duplicate_rows": 0,
    }
    false_but_internally_consistent["redteam_join"] = {
        "matched_unique_keys": 1,
        "unmatched_unique_keys": 0,
        "ambiguous_unique_keys": 0,
        "ambiguous_auth_rows": 0,
        "labelled_auth_rows": 1,
        "policy": (
            "evaluate only published unique keys with exactly one authentication "
            "match; exclude unmatched in the eligible LogOn horizon and ambiguous keys"
        ),
    }
    manifest_path.write_text(
        json.dumps(false_but_internally_consistent), encoding="utf-8"
    )
    rehash_artifact(manifest.run_dir, manifest_path)
    assert "red-team labelled event count differs from scores.parquet" in validate_run(
        manifest.run_dir
    ).errors

    inconsistent = missing
    inconsistent["redteam_join"] = {
        "matched_unique_keys": 2,
        "unmatched_unique_keys": 0,
        "ambiguous_unique_keys": 0,
        "ambiguous_auth_rows": 1,
        "labelled_auth_rows": 2,
        "policy": (
            "evaluate only published unique keys with exactly one authentication "
            "match; exclude unmatched in the eligible LogOn horizon and ambiguous keys"
        ),
    }
    manifest_path.write_text(json.dumps(inconsistent), encoding="utf-8")
    rehash_artifact(manifest.run_dir, manifest_path)
    assert "red-team reconciliation is invalid" in validate_run(
        manifest.run_dir
    ).errors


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
    source_payload = json.loads((manifests[0].run_dir / "manifest.json").read_text())
    derived_payload = json.loads((manifests[1].run_dir / "manifest.json").read_text())
    for payload in (source_payload, derived_payload):
        assert payload["configured_alert_budget_per_million"] in {100_000, 500_000}
        assert payload["target_validation_alert_count"] == 0
        assert payload["achieved_validation_alert_count"] == 0
        assert payload["achieved_validation_alerts_per_million"] == 0.0
        assert payload["threshold"] == 1.0
        assert payload["threshold_semantics"] == "strict"
    assert "derived_from_run_id" not in source_payload
    assert derived_payload["derived_from_run_id"] == manifests[0].run_id
    for manifest in manifests:
        scores = pl.read_parquet(manifest.run_dir / "scores.parquet")
        assert set(scores["threshold_semantics"].to_list()) == {"strict"}
        assert not scores["is_alert"].any()


def test_run_validation_recomputes_strict_alert_decisions(tmp_path: Path) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=100_000,
        run_root=tmp_path / "runs",
    )
    scores_path = manifest.run_dir / "scores.parquet"
    alerts_path = manifest.run_dir / "alerts.parquet"
    scores = pl.read_parquet(scores_path)
    corrupted = scores.with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.col("threshold"))
        .otherwise(pl.col("anomaly_score"))
        .alias("anomaly_score"),
        pl.when(pl.int_range(pl.len()) == 0)
        .then(True)
        .otherwise(pl.col("is_alert"))
        .alias("is_alert"),
    )
    corrupted.write_parquet(scores_path)
    corrupted.filter(pl.col("is_alert")).select(pl.read_parquet(alerts_path).columns).write_parquet(
        alerts_path
    )
    validation_path = manifest.run_dir / "validation.json"
    validation = json.loads(validation_path.read_text())
    for path in (scores_path, alerts_path):
        relative = path.relative_to(manifest.run_dir).as_posix()
        validation["artifact_hashes"][relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    validation_path.write_text(json.dumps(validation), encoding="utf-8")

    report = validate_run(manifest.run_dir)

    assert "score alert decisions do not match recorded threshold rule" in report.errors


def test_run_validation_rejects_rule_column_tampering_in_scores_and_alerts(
    tmp_path: Path,
) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=1_000_000,
        run_root=tmp_path / "runs",
    )
    for artifact_name in ("scores.parquet", "alerts.parquet"):
        for field in RULE_COLUMNS:
            tampered_run = tmp_path / f"tampered-{artifact_name}-{field}"
            shutil.copytree(manifest.run_dir, tampered_run)
            artifact = tampered_run / artifact_name
            frame = pl.read_parquet(artifact)
            assert frame.height > 0
            original = frame[field][0]
            if field == "threshold_semantics":
                changed = "strict" if original == "inclusive" else "inclusive"
            elif isinstance(original, int):
                changed = original + 1
            else:
                changed = float(original) + 0.01
            frame.with_columns(
                pl.lit(changed).cast(frame.schema[field]).alias(field)
            ).write_parquet(artifact)
            rehash_artifact(tampered_run, artifact)

            report = validate_run(tampered_run)

            assert (
                f"{artifact_name} threshold rule column differs from manifest: {field}"
                in report.errors
            )


def test_run_validation_requires_alerts_to_copy_all_filtered_score_fields(
    tmp_path: Path,
) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=1_000_000,
        run_root=tmp_path / "runs",
    )
    alerts_path = manifest.run_dir / "alerts.parquet"
    alerts = pl.read_parquet(alerts_path)
    assert alerts.height > 0
    alerts.with_columns(pl.lit("tampered-host").alias("source")).write_parquet(
        alerts_path
    )
    rehash_artifact(manifest.run_dir, alerts_path)

    report = validate_run(manifest.run_dir)

    assert "alerts are not an exact filtered copy of scores" in report.errors


def test_run_validation_rejects_missing_rule_columns_without_crashing(
    tmp_path: Path,
) -> None:
    config = prepared_config(tmp_path)
    manifest = run_experiment(
        config,
        model_name="rarity",
        seed=42,
        alert_budget_per_million=1_000_000,
        run_root=tmp_path / "runs",
    )
    for artifact_name in ("scores.parquet", "alerts.parquet"):
        tampered_run = tmp_path / f"missing-rule-{artifact_name}"
        shutil.copytree(manifest.run_dir, tampered_run)
        artifact = tampered_run / artifact_name
        pl.read_parquet(artifact).drop("validation_event_count").write_parquet(
            artifact
        )
        rehash_artifact(tampered_run, artifact)

        report = validate_run(tampered_run)

        assert (
            f"{artifact_name} threshold rule column is missing: validation_event_count"
            in report.errors
        )
