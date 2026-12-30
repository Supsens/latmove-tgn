"""Per-model hyper-parameter file loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from latmove_tgn.config import load_config
from latmove_tgn.models.hyperparams import (
    ModelHyperparams,
    load_model_hyperparams,
    model_family,
)
from latmove_tgn.models.registry import create_model
from latmove_tgn.models.star_tgn import STARTGNScorer
from latmove_tgn.models.star_tgn_v2 import STARTGNV2Scorer
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.models.tgn_attn import TGAttentionScorer


def test_ablation_names_share_the_base_family() -> None:
    assert model_family("tgn") == "tgn"
    assert model_family("tgn_no_memory") == "tgn"
    assert model_family("star_tgn_no_tpa") == "star_tgn"
    assert model_family("tgn_attn") == "tgn_attn"
    with pytest.raises(ValueError, match="unknown model"):
        model_family("tgn_v99")


def test_family_file_and_ablation_overlay_merge(
    tmp_path: Path,
) -> None:
    models_dir = tmp_path / "models"
    ablations_dir = tmp_path / "ablations"
    models_dir.mkdir()
    ablations_dir.mkdir()
    (models_dir / "tgn.yaml").write_text(
        "hidden_dim: 64\nlearning_rate: 0.001\nuse_memory: true\n",
        encoding="utf-8",
    )
    (ablations_dir / "tgn_no_memory.yaml").write_text(
        "use_memory: false\n",
        encoding="utf-8",
    )
    merged = load_model_hyperparams(
        "tgn_no_memory", models_dir, ablations_dir
    ).kwargs()
    assert merged == {
        "hidden_dim": 64,
        "learning_rate": 0.001,
        "use_memory": False,
    }


def test_missing_files_yield_empty_overrides(tmp_path: Path) -> None:
    hyperparams = load_model_hyperparams("tgn", tmp_path, tmp_path)
    assert hyperparams == ModelHyperparams()
    assert hyperparams.kwargs() == {}


def test_keys_outside_the_family_are_rejected(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "gru.yaml").write_text("neighbor_limit: 20\n", encoding="utf-8")
    with pytest.raises(ValueError, match="does not accept"):
        load_model_hyperparams("gru", models_dir, tmp_path)


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "tgn.yaml").write_text("dropout: 0.1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="does not accept"):
        load_model_hyperparams("tgn", models_dir, tmp_path)


def test_epochs_are_capped_by_the_experiment_limit(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (models_dir / "tgn.yaml").write_text(
        "hidden_dim: 16\nepochs: 500\n",
        encoding="utf-8",
    )
    scorer = create_model("tgn", 42, config, models_dir, tmp_path)
    assert isinstance(scorer, TGNScorer)
    assert scorer.hidden_dim == 16
    assert scorer.epochs == config.experiment.max_epochs


def test_registry_ablation_flags_survive_yaml_overrides(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    models_dir = tmp_path / "models"
    ablations_dir = tmp_path / "ablations"
    models_dir.mkdir()
    ablations_dir.mkdir()
    (ablations_dir / "tgn_no_memory.yaml").write_text(
        "use_memory: true\n",
        encoding="utf-8",
    )
    scorer = create_model("tgn_no_memory", 42, config, models_dir, ablations_dir)
    assert isinstance(scorer, TGNScorer)
    assert scorer.use_memory is False


def test_repository_model_files_load_for_every_family(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    for name in (
        "tgn",
        "tgn_attn",
        "tgn_no_time",
        "gru",
        "graphsage",
        "star_tgn",
        "star_tgn_v2",
        "star_tgn_v2_no_hard_negatives",
        "star_tgn_v2_no_grl",
        "star_tgn_v2_no_risk_gate",
        "xgboost_scenario",
    ):
        scorer = create_model(name, 42, config, Path("configs/models"), Path("configs/ablations"))
        assert scorer.model_name
    star = create_model("star_tgn", 42, config, Path("configs/models"), tmp_path)
    assert isinstance(star, STARTGNScorer)
    assert star.negative_count == 1


def test_registry_builds_star_tgn_v2_with_mechanisms(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    models_dir = Path("configs/models")
    ablations_dir = Path("configs/ablations")
    model = create_model("star_tgn_v2", 42, config, models_dir, ablations_dir)
    assert isinstance(model, STARTGNV2Scorer)
    assert model.hard_negative_rate == 0.5
    assert model.use_grl is True
    assert model.use_risk_gate is True

    no_hard = create_model(
        "star_tgn_v2_no_hard_negatives", 42, config, models_dir, ablations_dir
    )
    assert isinstance(no_hard, STARTGNV2Scorer)
    assert no_hard.hard_negative_rate == 0.0

    no_grl = create_model("star_tgn_v2_no_grl", 42, config, models_dir, ablations_dir)
    assert isinstance(no_grl, STARTGNV2Scorer)
    assert no_grl.use_grl is False

    no_gate = create_model(
        "star_tgn_v2_no_risk_gate", 42, config, models_dir, ablations_dir
    )
    assert isinstance(no_gate, STARTGNV2Scorer)
    assert no_gate.use_risk_gate is False


def test_registry_builds_tgn_attn_with_configured_heads(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    scorer = create_model("tgn_attn", 42, config, Path("configs/models"), tmp_path)
    assert isinstance(scorer, TGAttentionScorer)
    assert scorer.model_name == "tgn_attn"
    assert scorer.num_heads == 2
