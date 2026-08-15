"""Sequence-without-full-graph GRU link anomaly baseline."""

from collections import defaultdict
from collections.abc import Sequence
from math import sqrt
from pathlib import Path
from typing import cast

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor, nn
from torch.nn import functional as F

from latmove_tgn.models.base import ModelBatch
from latmove_tgn.training.checkpoint import (
    load_torch_checkpoint,
    save_torch_checkpoint,
)
from latmove_tgn.training.negative_sampling import TemporalNegativeSampler


class _GRULinkNetwork(nn.Module):
    def __init__(self, node_count: int, feature_dim: int, hidden_dim: int) -> None:
        super().__init__()
        self.node_embedding = nn.Embedding(node_count, hidden_dim)
        self.feature_projection = nn.Linear(feature_dim, hidden_dim)
        self.gru = nn.GRUCell(hidden_dim, hidden_dim)
        self.hidden_dim = hidden_dim

    def link_logits(
        self,
        features: Tensor,
        sources: Tensor,
        destinations: Tensor,
        source_state: Tensor,
    ) -> Tensor:
        context = torch.tanh(
            self.feature_projection(features)
            + self.node_embedding(sources)
            + source_state
        )
        destination = self.node_embedding(destinations)
        return torch.sum(context * destination, dim=1) / sqrt(self.hidden_dim)

    def update_state(
        self,
        features: Tensor,
        destinations: Tensor,
        previous_state: Tensor,
    ) -> Tensor:
        message = torch.tanh(
            self.feature_projection(features) + self.node_embedding(destinations)
        )
        return cast(Tensor, self.gru(message, previous_state))


class GRULinkScorer:
    """Per-source GRU state with self-supervised temporal link prediction."""

    model_name = "gru"

    def __init__(
        self,
        seed: int,
        hidden_dim: int = 32,
        epochs: int = 20,
        learning_rate: float = 0.01,
        device: str = "cpu",
    ) -> None:
        if hidden_dim <= 0 or epochs <= 0 or learning_rate <= 0:
            raise ValueError("hidden_dim, epochs, and learning_rate must be positive")
        self.seed = seed
        self.hidden_dim = hidden_dim
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.device = torch.device(device)
        self.node_to_index: dict[str, int] = {}
        self.feature_dim = 0
        self.network: _GRULinkNetwork | None = None
        self.online_state: dict[str, Tensor] = {}
        self.training_losses: list[float] = []

    @staticmethod
    def _nodes(batches: Sequence[ModelBatch]) -> list[str]:
        return sorted(
            {
                host
                for batch in batches
                for event in batch.events.events
                for host in (event.source_host, event.destination_host)
            }
        )

    def _build(self, batches: Sequence[ModelBatch]) -> None:
        if not batches:
            raise ValueError("GRU training requires at least one batch")
        torch.manual_seed(self.seed)
        self.node_to_index = {
            node: index for index, node in enumerate(self._nodes(batches), start=1)
        }
        self.feature_dim = batches[0].features.shape[1]
        if any(batch.features.shape[1] != self.feature_dim for batch in batches):
            raise ValueError("all GRU batches must share one feature dimension")
        self.network = _GRULinkNetwork(
            len(self.node_to_index) + 1,
            self.feature_dim,
            self.hidden_dim,
        ).to(self.device)

    def _require_network(self) -> _GRULinkNetwork:
        if self.network is None:
            raise RuntimeError("GRULinkScorer must be fitted before scoring")
        return self.network

    def _index(self, node: str) -> int:
        return self.node_to_index.get(node, 0)

    def _tensors(
        self,
        batch: ModelBatch,
        destinations: Sequence[str] | None = None,
    ) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        destination_nodes = (
            tuple(destinations)
            if destinations is not None
            else tuple(event.destination_host for event in batch.events.events)
        )
        features = torch.as_tensor(
            batch.features,
            dtype=torch.float32,
            device=self.device,
        )
        sources = torch.tensor(
            [self._index(event.source_host) for event in batch.events.events],
            dtype=torch.long,
            device=self.device,
        )
        destination_indices = torch.tensor(
            [self._index(node) for node in destination_nodes],
            dtype=torch.long,
            device=self.device,
        )
        state = torch.stack(
            [
                self.online_state.get(
                    event.source_host,
                    torch.zeros(
                        self.hidden_dim,
                        dtype=torch.float32,
                        device=self.device,
                    ),
                )
                for event in batch.events.events
            ]
        )
        return features, sources, destination_indices, state

    def _normal_logits(
        self,
        batch: ModelBatch,
        destinations: Sequence[str] | None = None,
    ) -> Tensor:
        features, sources, destination_indices, state = self._tensors(
            batch,
            destinations,
        )
        return self._require_network().link_logits(
            features,
            sources,
            destination_indices,
            state,
        )

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        self._build(batches)
        network = self._require_network()
        optimizer = torch.optim.Adam(network.parameters(), lr=self.learning_rate)
        self.training_losses.clear()
        for epoch in range(self.epochs):
            self.reset_state()
            sampler = TemporalNegativeSampler(self.seed + epoch)
            epoch_losses: list[float] = []
            pending_losses: list[Tensor] = []
            optimizer.zero_grad()
            for batch_index, batch in enumerate(batches):
                network.train()
                positive_logits = self._normal_logits(batch)
                positive_loss = F.binary_cross_entropy_with_logits(
                    positive_logits,
                    torch.ones_like(positive_logits),
                )
                negative_destinations: list[str] = []
                negative_rows: list[int] = []
                for row_index, event in enumerate(batch.events.events):
                    try:
                        negative = sampler.sample(
                            event.source_host,
                            event.destination_host,
                            1,
                        )[0]
                    except ValueError:
                        continue
                    negative_destinations.append(negative)
                    negative_rows.append(row_index)
                loss = positive_loss
                if negative_rows:
                    features = batch.features[negative_rows]
                    negative_events = tuple(
                        batch.events.events[index] for index in negative_rows
                    )
                    from latmove_tgn.contracts import EventBatch

                    negative_batch = ModelBatch(
                        EventBatch(negative_events),
                        features,
                    )
                    negative_logits = self._normal_logits(
                        negative_batch,
                        negative_destinations,
                    )
                    loss = loss + F.binary_cross_entropy_with_logits(
                        negative_logits,
                        torch.zeros_like(negative_logits),
                    )
                epoch_losses.append(float(loss.detach()))
                pending_losses.append(loss)
                self._observe_training(batch)
                sampler.observe_edges(
                    (event.source_host, event.destination_host)
                    for event in batch.events.events
                )
                window_complete = len(pending_losses) == 32
                epoch_complete = batch_index == len(batches) - 1
                if window_complete or epoch_complete:
                    torch.stack(pending_losses).mean().backward()  # type: ignore[no-untyped-call]
                    optimizer.step()
                    pending_losses.clear()
                    self._detach_online_state()
                    if not epoch_complete:
                        optimizer.zero_grad()
            self.training_losses.append(float(np.mean(epoch_losses)))
        self.reset_state()
        network.eval()

    def score_before_observe(
        self,
        batch: ModelBatch,
    ) -> NDArray[np.float64]:
        self._require_network().eval()
        with torch.no_grad():
            normal_probability = torch.sigmoid(self._normal_logits(batch))
        return np.asarray(
            1.0 - normal_probability.detach().cpu().numpy(),
            dtype=np.float64,
        )

    def _update_online_state(self, batch: ModelBatch, track_gradients: bool) -> None:
        network = self._require_network()
        if track_gradients:
            network.train()
        else:
            network.eval()
        features, _sources, destinations, state = self._tensors(batch)
        if track_gradients:
            updated = network.update_state(features, destinations, state)
        else:
            with torch.no_grad():
                updated = network.update_state(features, destinations, state)
        grouped: dict[str, list[Tensor]] = defaultdict(list)
        for event, value in zip(batch.events.events, updated, strict=True):
            grouped[event.source_host].append(
                value if track_gradients else value.detach()
            )
        for source, values in grouped.items():
            self.online_state[source] = torch.stack(values).mean(dim=0)

    def _observe_training(self, batch: ModelBatch) -> None:
        self._update_online_state(batch, track_gradients=True)

    def _detach_online_state(self) -> None:
        self.online_state = {
            node: state.detach() for node, state in self.online_state.items()
        }

    def observe(self, batch: ModelBatch) -> None:
        self._update_online_state(batch, track_gradients=False)

    def reset_state(self) -> None:
        self.online_state.clear()

    def save(self, path: Path) -> None:
        network = self._require_network()
        save_torch_checkpoint(
            path,
            {
                "kind": self.model_name,
                "seed": self.seed,
                "hidden_dim": self.hidden_dim,
                "epochs": self.epochs,
                "learning_rate": self.learning_rate,
                "feature_dim": self.feature_dim,
                "node_to_index": self.node_to_index,
                "model_state": network.state_dict(),
                "online_state": self.online_state,
                "training_losses": self.training_losses,
            },
        )

    @classmethod
    def load(cls, path: Path) -> "GRULinkScorer":
        payload = load_torch_checkpoint(path)
        if payload.get("kind") != cls.model_name:
            raise ValueError("checkpoint is not a GRU scorer")
        scorer = cls(
            seed=cast(int, payload["seed"]),
            hidden_dim=cast(int, payload["hidden_dim"]),
            epochs=cast(int, payload["epochs"]),
            learning_rate=cast(float, payload["learning_rate"]),
        )
        scorer.feature_dim = cast(int, payload["feature_dim"])
        scorer.node_to_index = cast(dict[str, int], payload["node_to_index"])
        scorer.network = _GRULinkNetwork(
            len(scorer.node_to_index) + 1,
            scorer.feature_dim,
            scorer.hidden_dim,
        ).to(scorer.device)
        scorer.network.load_state_dict(
            cast(dict[str, Tensor], payload["model_state"])
        )
        scorer.network.eval()
        scorer.online_state = {
            node: tensor.to(scorer.device)
            for node, tensor in cast(dict[str, Tensor], payload["online_state"]).items()
        }
        scorer.training_losses = cast(list[float], payload["training_losses"])
        return scorer
