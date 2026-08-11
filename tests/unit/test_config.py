from pathlib import Path

import pytest
from pydantic import ValidationError

from latmove_tgn.config import AppConfig, load_config


def test_split_boundaries_must_be_ordered() -> None:
    with pytest.raises(ValidationError, match="train_end"):
        AppConfig.model_validate(
            {"split": {"train_end": 20, "validation_end": 20}}
        )


def test_path_hop_bounds_must_be_consistent() -> None:
    with pytest.raises(ValidationError, match="max_hops"):
        AppConfig.model_validate(
            {"path": {"min_hops": 4, "max_hops": 3}}
        )


def test_dev_config_uses_research_seeds_and_fixture() -> None:
    config = load_config(Path("configs/dev.yaml"))
    assert config.experiment.seeds == (42, 43, 44)
    assert config.experiment.models == ("rarity", "tgn")
    assert config.dataset.name == "fixture"
    assert config.path.min_hops == 2
    assert config.path.max_hops == 5


def test_paper_config_contains_full_comparison() -> None:
    config = load_config(Path("configs/paper.yaml"))
    assert config.experiment.models == (
        "rarity",
        "isolation_forest",
        "gru",
        "graphsage",
        "tgn",
    )
    assert config.experiment.alert_budgets_per_million == (10, 100, 1000)
    assert config.experiment.ablations == (
        "tgn_no_time",
        "tgn_no_memory",
        "tgn_no_edge_features",
    )
    assert config.dataset.name == "lanl"
