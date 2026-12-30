import json
from pathlib import Path

from latmove_tgn.config import load_config
from latmove_tgn.data.preprocess import preprocess_lanl
from latmove_tgn.evaluation.evaluator import run_experiment


def test_fixture_scores_reconstruct_known_connected_attack_path(
    tmp_path: Path,
) -> None:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    config = config.model_copy(update={"dataset": dataset})
    preprocess_lanl(config)
    manifest = run_experiment(
        config,
        "rarity",
        seed=42,
        alert_budget_per_million=1_000_000,
        run_root=tmp_path / "runs",
    )
    paths = json.loads((manifest.run_dir / "paths.json").read_text())
    assert any(path["event_ids"] == ["2", "4"] for path in paths)
