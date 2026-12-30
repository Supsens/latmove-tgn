"""Configured model construction."""

from pathlib import Path

from latmove_tgn.config import AppConfig
from latmove_tgn.models.base import EventScorer
from latmove_tgn.models.feature_models import (
    IsolationForestScorer,
    XGBoostScenarioScorer,
)
from latmove_tgn.models.graphsage import GraphSAGELinkScorer
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.hyperparams import load_model_hyperparams
from latmove_tgn.models.rarity import PairRarityScorer
from latmove_tgn.models.star_tgn import STARTGNScorer
from latmove_tgn.models.star_tgn_v2 import STARTGNV2Scorer
from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.models.tgn_attn import TGAttentionScorer
from latmove_tgn.training.device import resolve_torch_device


def _epochs(config: AppConfig, configured: int | None) -> int:
    """Cap a model file's epoch budget at the experiment-wide limit."""

    limit = config.experiment.max_epochs
    return limit if configured is None else min(configured, limit)


def create_model(
    model_name: str,
    seed: int,
    config: AppConfig,
    models_dir: Path = Path("configs/models"),
    ablations_dir: Path = Path("configs/ablations"),
) -> EventScorer:
    """Construct one model with experiment-wide optimization limits."""

    if model_name == "star_tgn_hybrid_no_flow":
        raise ValueError("Use star_tgn_hybrid on the authentication-only dataset for the no-flow ablation; a model alias cannot remove flow features safely.")
    hyperparams = load_model_hyperparams(model_name, models_dir, ablations_dir)
    kwargs = hyperparams.kwargs()
    kwargs.pop("epochs", None)
    epochs = _epochs(config, hyperparams.epochs)
    device = str(resolve_torch_device(config.experiment.device))
    if model_name.startswith("star_tgn_hybrid") or model_name == "tgn_gru_mean":
        return STARTGNHybridScorer(seed=seed, epochs=epochs, device=device,
            fusion="average" if model_name == "tgn_gru_mean" else "learned",
            use_risk=model_name != "star_tgn_hybrid_no_risk",
            use_path_context=model_name != "star_tgn_hybrid_no_path",
            use_sequence=model_name != "star_tgn_hybrid_no_sequence", **kwargs)
    if model_name == "rarity":
        return PairRarityScorer()
    if model_name == "isolation_forest":
        return IsolationForestScorer(seed=seed)
    if model_name == "xgboost_scenario":
        return XGBoostScenarioScorer(seed=seed, **kwargs)
    if model_name == "gru":
        return GRULinkScorer(seed=seed, epochs=epochs, device=device, **kwargs)
    if model_name == "graphsage":
        return GraphSAGELinkScorer(seed=seed, epochs=epochs, device=device, **kwargs)
    if model_name == "tgn":
        return TGNScorer(seed=seed, epochs=epochs, device=device, **kwargs)
    if model_name == "tgn_attn":
        return TGAttentionScorer(seed=seed, epochs=epochs, device=device, **kwargs)
    if model_name == "tgn_no_time":
        kwargs.pop("use_time_encoding", None)
        return TGNScorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_time_encoding=False,
            **kwargs,
        )
    if model_name == "tgn_no_memory":
        kwargs.pop("use_memory", None)
        return TGNScorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_memory=False,
            **kwargs,
        )
    if model_name == "tgn_no_edge_features":
        kwargs.pop("use_edge_features", None)
        return TGNScorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_edge_features=False,
            **kwargs,
        )
    if model_name == "star_tgn":
        return STARTGNScorer(seed=seed, epochs=epochs, device=device, **kwargs)
    if model_name == "star_tgn_no_rps":
        return STARTGNScorer(seed=seed, epochs=epochs, device=device, use_rps=False, **kwargs)
    if model_name == "star_tgn_no_rse":
        return STARTGNScorer(seed=seed, epochs=epochs, device=device, use_rse=False, **kwargs)
    if model_name == "star_tgn_no_tpa":
        return STARTGNScorer(seed=seed, epochs=epochs, device=device, use_tpa=False, **kwargs)
    if model_name == "star_tgn_no_tim":
        return STARTGNScorer(seed=seed, epochs=epochs, device=device, use_tim=False, **kwargs)
    if model_name == "star_tgn_v2":
        return STARTGNV2Scorer(seed=seed, epochs=epochs, device=device, **kwargs)
    if model_name == "star_tgn_v2_no_hard_negatives":
        kwargs.pop("hard_negative_rate", None)
        return STARTGNV2Scorer(
            seed=seed,
            epochs=epochs,
            device=device,
            hard_negative_rate=0.0,
            **kwargs,
        )
    if model_name == "star_tgn_v2_no_grl":
        kwargs.pop("use_grl", None)
        return STARTGNV2Scorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_grl=False,
            **kwargs,
        )
    if model_name == "star_tgn_v2_no_risk_gate":
        kwargs.pop("use_risk_gate", None)
        return STARTGNV2Scorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_risk_gate=False,
            **kwargs,
        )
    raise ValueError(f"unknown model {model_name!r}")
