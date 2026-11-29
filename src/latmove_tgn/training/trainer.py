"""Training entry points shared by experiment orchestration."""

from collections.abc import Sequence
from dataclasses import dataclass

from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.tgn import TGNScorer


@dataclass(frozen=True, slots=True)
class TrainingReport:
    model_name: str
    initial_loss: float
    final_loss: float
    epochs: int
    parameter_count: int


def train_self_supervised(
    model: TGNScorer,
    train_batches: Sequence[ModelBatch],
) -> TrainingReport:
    """Fit the TGN without red-team labels and summarize optimization."""

    model.fit(train_batches)
    network = model._require_network()
    return TrainingReport(
        model_name=model.model_name,
        initial_loss=model.training_losses[0],
        final_loss=model.training_losses[-1],
        epochs=len(model.training_losses),
        parameter_count=sum(parameter.numel() for parameter in network.parameters()),
    )
