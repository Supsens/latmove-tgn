import csv
import json
import shutil
from pathlib import Path

from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation.evaluator import run_experiment
from latmove_tgn.reporting.aggregate import build_results
from latmove_tgn.reporting.validate import validate_results


def make_runs(tmp_path: Path) -> Path:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    config = config.model_copy(update={"dataset": dataset})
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
