"""Validated project configuration."""

from pathlib import Path
from typing import Literal, cast

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FrozenModel(BaseModel):
    """Immutable strict configuration base."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class DatasetConfig(FrozenModel):
    name: Literal["fixture", "lanl", "scenario"] = "fixture"
    auth_path: Path = Path("data/fixtures/auth_small.txt")
    redteam_path: Path = Path("data/fixtures/redteam_small.txt")
    processed_dir: Path = Path("data/processed/fixture")
    scenario_path: Path = Path("data/scenarios/controlled_auth.csv")


class SplitConfig(FrozenModel):
    train_end: int = Field(default=115_200, gt=0)
    validation_end: int = Field(default=147_600, gt=0)

    @model_validator(mode="after")
    def validate_order(self) -> "SplitConfig":
        if self.train_end >= self.validation_end:
            raise ValueError("train_end must be before validation_end")
        return self


class SubsetConfig(FrozenModel):
    attack_window_before_seconds: int = Field(default=3_600, ge=0)
    attack_window_after_seconds: int = Field(default=3_600, ge=0)
    benign_stride: int = Field(default=10, gt=0)
    max_train_events: int = Field(default=250_000, gt=0)
    max_validation_events: int = Field(default=100_000, gt=0)
    max_test_events: int = Field(default=250_000, gt=0)


class PathConfig(FrozenModel):
    edge_threshold: float = Field(default=0.8, ge=0.0, le=1.0)
    max_gap_seconds: int = Field(default=1_800, gt=0)
    min_hops: int = Field(default=2, ge=2)
    max_hops: int = Field(default=5, ge=2)
    beam_width: int = Field(default=20, gt=0)

    @model_validator(mode="after")
    def validate_hops(self) -> "PathConfig":
        if self.max_hops < self.min_hops:
            raise ValueError("max_hops must be greater than or equal to min_hops")
        return self


class ExperimentConfig(FrozenModel):
    seeds: tuple[int, ...] = (42, 43, 44)
    models: tuple[str, ...] = ("rarity", "tgn")
    ablations: tuple[str, ...] = ()
    alert_budgets_per_million: tuple[int, ...] = (100,)
    device: Literal["auto", "cpu", "cuda"] = "auto"
    max_epochs: int = Field(default=20, gt=0)
    patience: int = Field(default=5, gt=0)
    bootstrap_samples: int = Field(default=2_000, gt=0)

    @model_validator(mode="after")
    def validate_matrix(self) -> "ExperimentConfig":
        if not self.seeds or len(set(self.seeds)) != len(self.seeds):
            raise ValueError("seeds must be non-empty and unique")
        if not self.models or len(set(self.models)) != len(self.models):
            raise ValueError("models must be non-empty and unique")
        if len(set(self.ablations)) != len(self.ablations):
            raise ValueError("ablations must be unique")
        if not self.alert_budgets_per_million:
            raise ValueError("alert_budgets_per_million must not be empty")
        if any(budget <= 0 or budget > 1_000_000 for budget in self.alert_budgets_per_million):
            raise ValueError("alert budgets must be in [1, 1_000_000]")
        return self


class AppConfig(FrozenModel):
    dataset: DatasetConfig = Field(default_factory=DatasetConfig)
    split: SplitConfig = Field(default_factory=SplitConfig)
    subset: SubsetConfig = Field(default_factory=SubsetConfig)
    path: PathConfig = Field(default_factory=PathConfig)
    experiment: ExperimentConfig = Field(default_factory=ExperimentConfig)
    feature_version: str = "causal-v1"


def load_config(path: Path) -> AppConfig:
    """Load a YAML configuration through the strict application schema."""

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"configuration must be a mapping: {path}")
    return AppConfig.model_validate(cast(dict[str, object], raw))
