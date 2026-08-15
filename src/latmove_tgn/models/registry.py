"""Configured model construction."""

from latmove_tgn.config import AppConfig
from latmove_tgn.models.base import EventScorer
from latmove_tgn.models.feature_models import IsolationForestScorer
from latmove_tgn.models.graphsage import GraphSAGELinkScorer
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.rarity import PairRarityScorer
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.training.device import resolve_torch_device


def create_model(
    model_name: str,
    seed: int,
    config: AppConfig,
) -> EventScorer:
    """Construct one model with experiment-wide optimization limits."""

    epochs = config.experiment.max_epochs
    device = str(resolve_torch_device(config.experiment.device))
    if model_name == "rarity":
        return PairRarityScorer()
    if model_name == "isolation_forest":
        return IsolationForestScorer(seed=seed)
    if model_name == "gru":
        return GRULinkScorer(seed=seed, epochs=epochs, device=device)
    if model_name == "graphsage":
        return GraphSAGELinkScorer(seed=seed, epochs=epochs, device=device)
    if model_name == "tgn":
        return TGNScorer(seed=seed, epochs=epochs, device=device)
    if model_name == "tgn_no_time":
        return TGNScorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_time_encoding=False,
        )
    if model_name == "tgn_no_memory":
        return TGNScorer(seed=seed, epochs=epochs, device=device, use_memory=False)
    if model_name == "tgn_no_edge_features":
        return TGNScorer(
            seed=seed,
            epochs=epochs,
            device=device,
            use_edge_features=False,
        )
    raise ValueError(f"unknown model {model_name!r}")
