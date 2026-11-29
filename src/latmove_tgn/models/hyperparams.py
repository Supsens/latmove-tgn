"""Per-model hyper-parameter files under ``configs/models``.

Experiment matrices stay authoritative for *which* model, seed, and budget to
run. These YAML files only tune one model family's constructor knobs
(``hidden_dim``, ``learning_rate``, ...), so a sweep edits
``configs/models/tgn.yaml`` without inventing a new registry name.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict

ModelFamily = Literal[
    "star_tgn_hybrid",
    "tgn",
    "tgn_attn",
    "star_tgn",
    "star_tgn_v2",
    "gru",
    "graphsage",
    "rarity",
    "isolation_forest",
    "xgboost_scenario",
]

MODEL_FAMILIES: dict[str, ModelFamily] = {
    "star_tgn_hybrid": "star_tgn_hybrid",
    "tgn_gru_mean": "star_tgn_hybrid",
    "star_tgn_hybrid_no_risk": "star_tgn_hybrid",
    "star_tgn_hybrid_no_path": "star_tgn_hybrid",
    "star_tgn_hybrid_no_sequence": "star_tgn_hybrid",
    "star_tgn_hybrid_no_flow": "star_tgn_hybrid",
    "tgn": "tgn",
    "tgn_attn": "tgn_attn",
    "tgn_no_time": "tgn",
    "tgn_no_memory": "tgn",
    "tgn_no_edge_features": "tgn",
    "star_tgn": "star_tgn",
    "star_tgn_no_rps": "star_tgn",
    "star_tgn_no_rse": "star_tgn",
    "star_tgn_no_tpa": "star_tgn",
    "star_tgn_no_tim": "star_tgn",
    "star_tgn_v2": "star_tgn_v2",
    "star_tgn_v2_no_hard_negatives": "star_tgn_v2",
    "star_tgn_v2_no_grl": "star_tgn_v2",
    "star_tgn_v2_no_risk_gate": "star_tgn_v2",
    "gru": "gru",
    "graphsage": "graphsage",
    "rarity": "rarity",
    "isolation_forest": "isolation_forest",
    "xgboost_scenario": "xgboost_scenario",
}

ALLOWED_KEYS: dict[ModelFamily, frozenset[str]] = {
    "star_tgn_hybrid": frozenset({"hidden_dim", "epochs", "learning_rate", "neighbor_limit", "risk_decay_seconds", "risk_propagate"}),
    "tgn": frozenset(
        {
            "hidden_dim",
            "epochs",
            "learning_rate",
            "neighbor_limit",
            "use_time_encoding",
            "use_memory",
            "use_edge_features",
            "negative_count",
        }
    ),
    "tgn_attn": frozenset(
        {
            "hidden_dim",
            "epochs",
            "learning_rate",
            "neighbor_limit",
            "num_heads",
            "use_time_encoding",
            "use_memory",
            "use_edge_features",
            "negative_count",
        }
    ),
    "star_tgn": frozenset(
        {
            "hidden_dim",
            "epochs",
            "learning_rate",
            "neighbor_limit",
            "negative_count",
            "risk_decay_seconds",
            "risk_propagate",
            "novelty_seed",
            "technique_mask_probability",
        }
    ),
    "star_tgn_v2": frozenset(
        {
            "hidden_dim",
            "epochs",
            "learning_rate",
            "neighbor_limit",
            "negative_count",
            "risk_decay_seconds",
            "risk_propagate",
            "novelty_seed",
            "technique_mask_probability",
            "hard_negative_rate",
            "grl_weight",
            "grl_lambda_max",
            "use_grl",
            "use_risk_gate",
        }
    ),
    "gru": frozenset({"hidden_dim", "epochs", "learning_rate"}),
    "graphsage": frozenset({"hidden_dim", "epochs", "learning_rate"}),
    "rarity": frozenset(),
    "isolation_forest": frozenset(),
    "xgboost_scenario": frozenset(
        {"n_estimators", "max_depth", "learning_rate"}
    ),
}


class ModelHyperparams(BaseModel):
    """Optional constructor overrides; ``None`` keeps the scorer default."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hidden_dim: int | None = None
    epochs: int | None = None
    learning_rate: float | None = None
    neighbor_limit: int | None = None
    use_time_encoding: bool | None = None
    use_memory: bool | None = None
    use_edge_features: bool | None = None
    negative_count: int | None = None
    num_heads: int | None = None
    risk_decay_seconds: float | None = None
    risk_propagate: float | None = None
    novelty_seed: float | None = None
    technique_mask_probability: float | None = None
    hard_negative_rate: float | None = None
    grl_weight: float | None = None
    grl_lambda_max: float | None = None
    use_grl: bool | None = None
    use_risk_gate: bool | None = None
    n_estimators: int | None = None
    max_depth: int | None = None

    def kwargs(self) -> dict[str, Any]:
        """Return only the explicitly configured constructor arguments."""

        return {
            name: value
            for name, value in self.model_dump().items()
            if value is not None
        }

    def identity(self) -> dict[str, Any]:
        """Return the configuration that must be part of a run identity."""

        return self.kwargs()


def model_family(model_name: str) -> ModelFamily:
    """Map a registry name (including ablations) to its hyper-parameter family."""

    try:
        return MODEL_FAMILIES[model_name]
    except KeyError as error:
        raise ValueError(f"unknown model {model_name!r}") from error


def load_model_hyperparams(
    model_name: str,
    models_dir: Path = Path("configs/models"),
    ablations_dir: Path = Path("configs/ablations"),
) -> ModelHyperparams:
    """Load family defaults, then ablation overlays, for one registry name."""

    family = model_family(model_name)
    allowed = ALLOWED_KEYS[family]
    merged: dict[str, Any] = {}
    for path in (models_dir / f"{family}.yaml", ablations_dir / f"{model_name}.yaml"):
        if not path.is_file():
            continue
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if raw is None:
            continue
        if not isinstance(raw, dict):
            raise ValueError(f"hyper-parameter file must be a mapping: {path}")
        unexpected = sorted(set(raw) - allowed)
        if unexpected:
            raise ValueError(
                f"hyper-parameter file {path} has keys {unexpected} "
                f"that model family {family!r} does not accept"
            )
        merged.update(raw)
    return ModelHyperparams.model_validate(merged)
