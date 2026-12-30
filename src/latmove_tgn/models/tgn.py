"""Causal Temporal Graph Network for authentication-link anomaly scoring."""

import hashlib
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import cast

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor, nn
from torch.nn import functional as F

from latmove_tgn.contracts import EventBatch
from latmove_tgn.features.causal_features import FeatureVocabulary
from latmove_tgn.features.counterfactual_auth import AuthTrainingHistory
from latmove_tgn.features.message_encoder import MessageEncoder
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.training.checkpoint import (
    load_torch_checkpoint,
    save_torch_checkpoint,
)
from latmove_tgn.training.negative_sampling import TemporalNegativeSampler


class _TimeEncoder(nn.Module):
    def __init__(self, hidden_dim: int) -> None:
        super().__init__()
        self.linear = nn.Linear(1, hidden_dim)

    def forward(self, delta_seconds: Tensor) -> Tensor:
        return torch.cos(self.linear(torch.log1p(delta_seconds)))


class _TGNNetwork(nn.Module):
    def __init__(self, feature_dim: int, hidden_dim: int) -> None:
        super().__init__()
        self.edge_encoder = MessageEncoder(feature_dim, hidden_dim)
        self.time_encoder = _TimeEncoder(hidden_dim)
        self.predictor = nn.Sequential(
            nn.Linear(hidden_dim * 5, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        )
        self.message_projection = nn.Sequential(
            nn.Linear(hidden_dim * 4, hidden_dim),
            nn.Tanh(),
        )
        self.memory_updater = nn.GRUCell(hidden_dim, hidden_dim)
        self.hidden_dim = hidden_dim

    def score_logits(
        self,
        edge_features: Tensor,
        source_memory: Tensor,
        destination_memory: Tensor,
        time_features: Tensor,
        neighbour_context: Tensor,
    ) -> Tensor:
        context = torch.cat(
            (
                source_memory,
                destination_memory,
                time_features,
                edge_features,
                neighbour_context,
            ),
            dim=1,
        )
        return cast(Tensor, self.predictor(context).squeeze(1))

    def messages(
        self,
        edge_features: Tensor,
        source_memory: Tensor,
        destination_memory: Tensor,
        time_features: Tensor,
    ) -> Tensor:
        return cast(
            Tensor,
            self.message_projection(
                torch.cat(
                    (
                        edge_features,
                        source_memory,
                        destination_memory,
                        time_features,
                    ),
                    dim=1,
                )
            ),
        )


class TGNScorer:
    """Memory, clock, and recent-neighbour temporal link predictor."""

    model_name = "tgn"

    def __init__(
        self,
        seed: int,
        hidden_dim: int = 32,
        epochs: int = 20,
        learning_rate: float = 0.01,
        neighbor_limit: int = 10,
        negative_count: int = 1,
        use_time_encoding: bool = True,
        use_memory: bool = True,
        use_edge_features: bool = True,
        device: str = "cpu",
    ) -> None:
        if (
            hidden_dim <= 0
            or epochs <= 0
            or learning_rate <= 0
            or neighbor_limit <= 0
            or negative_count <= 0
        ):
            raise ValueError("TGN dimensions, epochs, rate, and neighbour limit must be positive")
        self.seed = seed
        self.hidden_dim = hidden_dim
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.neighbor_limit = neighbor_limit
        self.negative_count = negative_count
        self.use_time_encoding = use_time_encoding
        self.use_memory = use_memory
        self.use_edge_features = use_edge_features
        self.device = torch.device(device)
        self.node_to_index: dict[str, int] = {}
        self.feature_dim = 0
        self.network: _TGNNetwork | None = None
        self.memory: dict[int, Tensor] = {}
        self.last_update: dict[int, int] = {}
        self.recent_neighbors: dict[int, list[int]] = defaultdict(list)
        self.observed_event_ids: list[int] = []
        self.last_timestamp: int | None = None
        self.training_losses: list[float] = []

    @property
    def ablation_flags(self) -> dict[str, bool]:
        return {
            "time_encoding": self.use_time_encoding,
            "memory": self.use_memory,
            "edge_features": self.use_edge_features,
        }

    @staticmethod
    def event_signature(batches: Sequence[ModelBatch]) -> str:
        digest = hashlib.sha256()
        for batch in batches:
            for event in batch.events.events:
                digest.update(
                    (
                        f"{event.event_id}|{event.timestamp}|{event.source_host}|"
                        f"{event.destination_host}\n"
                    ).encode()
                )
        return digest.hexdigest()

    def _require_network(self) -> _TGNNetwork:
        if self.network is None:
            raise RuntimeError("TGNScorer must be fitted before scoring")
        return self.network

    def _build(self, batches: Sequence[ModelBatch]) -> None:
        if not batches:
            raise ValueError("TGN training requires at least one batch")
        torch.manual_seed(self.seed)
        nodes = sorted(
            {
                host
                for batch in batches
                for event in batch.events.events
                for host in (event.source_host, event.destination_host)
            }
        )
        self.node_to_index = {
            node: index for index, node in enumerate(nodes, start=1)
        }
        self.feature_dim = batches[0].features.shape[1]
        if any(batch.features.shape[1] != self.feature_dim for batch in batches):
            raise ValueError("all TGN batches must share one feature dimension")
        self.network = _TGNNetwork(self.feature_dim, self.hidden_dim).to(self.device)

    def _index(self, node: str) -> int:
        index = self.node_to_index.get(node)
        if index is None:
            index = len(self.node_to_index) + 1
            self.node_to_index[node] = index
        return index

    def _zero(self) -> Tensor:
        return torch.zeros(self.hidden_dim, dtype=torch.float32, device=self.device)

    def _node_memory(self, index: int) -> Tensor:
        if not self.use_memory:
            return self._zero()
        return self.memory.get(index, self._zero())

    def _indices(
        self,
        batch: ModelBatch,
        destinations: Sequence[str] | None = None,
    ) -> tuple[Tensor, Tensor]:
        destination_nodes = (
            tuple(destinations)
            if destinations is not None
            else tuple(event.destination_host for event in batch.events.events)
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
        return sources, destination_indices

    def _memory_matrix(self, indices: Tensor) -> Tensor:
        return torch.stack([self._node_memory(int(index)) for index in indices])

    def _time_matrix(
        self,
        sources: Tensor,
        destinations: Tensor,
        timestamp: int,
    ) -> Tensor:
        if not self.use_time_encoding:
            return torch.zeros(
                (len(sources), self.hidden_dim),
                dtype=torch.float32,
                device=self.device,
            )
        deltas = []
        for source, destination in zip(
            sources.tolist(),
            destinations.tolist(),
            strict=True,
        ):
            most_recent = max(
                self.last_update.get(int(source), timestamp),
                self.last_update.get(int(destination), timestamp),
            )
            deltas.append(max(0, timestamp - most_recent))
        values = torch.tensor(deltas, dtype=torch.float32, device=self.device).reshape(-1, 1)
        return cast(Tensor, self._require_network().time_encoder(values))

    def _neighbour_matrix(self, sources: Tensor, destinations: Tensor) -> Tensor:
        rows = []
        for source, destination in zip(
            sources.tolist(),
            destinations.tolist(),
            strict=True,
        ):
            neighbours = (
                self.recent_neighbors.get(int(source), [])
                + self.recent_neighbors.get(int(destination), [])
            )[-self.neighbor_limit :]
            if not neighbours or not self.use_memory:
                rows.append(self._zero())
            else:
                rows.append(
                    torch.stack(
                        [self._node_memory(index) for index in neighbours]
                    ).mean(dim=0)
                )
        return torch.stack(rows)

    def _edge_matrix(self, batch: ModelBatch) -> Tensor:
        if not self.use_edge_features:
            return torch.zeros(
                (len(batch.events.events), self.hidden_dim),
                dtype=torch.float32,
                device=self.device,
            )
        return cast(
            Tensor,
            self._require_network().edge_encoder(
                torch.as_tensor(
                    batch.features,
                    dtype=torch.float32,
                    device=self.device,
                )
            ),
        )

    def _validate_order(self, timestamp: int) -> None:
        if self.last_timestamp is not None and timestamp < self.last_timestamp:
            raise ValueError(
                f"TGN batch is out of order: {timestamp} follows {self.last_timestamp}"
            )

    def _normal_logits(
        self,
        batch: ModelBatch,
        destinations: Sequence[str] | None = None,
    ) -> Tensor:
        self._validate_order(batch.timestamp)
        sources, destination_indices = self._indices(batch, destinations)
        return self._require_network().score_logits(
            self._edge_matrix(batch),
            self._memory_matrix(sources),
            self._memory_matrix(destination_indices),
            self._time_matrix(sources, destination_indices, batch.timestamp),
            self._neighbour_matrix(sources, destination_indices),
        )

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        self._fit_links(batches)

    def fit_auth_comparison(
        self,
        batches: Sequence[ModelBatch],
        vocabulary: FeatureVocabulary,
        feature_mean: NDArray[np.float64],
        feature_std: NDArray[np.float64],
        *,
        recompute: bool,
    ) -> None:
        """Fit one auth-only control arm with common same-timestamp exclusions."""
        self._fit_links(batches, vocabulary, (feature_mean, feature_std), recompute=recompute)

    def _fit_links(
        self,
        batches: Sequence[ModelBatch],
        vocabulary: FeatureVocabulary | None = None,
        scaling: tuple[NDArray[np.float64], NDArray[np.float64]] | None = None,
        *,
        recompute: bool = False,
    ) -> None:
        self._build(batches)
        network = self._require_network()
        optimizer = torch.optim.Adam(network.parameters(), lr=self.learning_rate)
        self.training_losses.clear()
        for epoch in range(self.epochs):
            self.reset_state()
            sampler = TemporalNegativeSampler(self.seed + epoch)
            history = AuthTrainingHistory(vocabulary) if recompute and vocabulary else None
            losses: list[float] = []
            pending_losses: list[Tensor] = []
            optimizer.zero_grad()
            for batch_index, batch in enumerate(batches):
                network.train()
                positive_logits = self._normal_logits(batch)
                loss = F.binary_cross_entropy_with_logits(
                    positive_logits,
                    torch.ones_like(positive_logits),
                )
                negative_destinations: list[str] = []
                negative_rows: list[int] = []
                observed_edges = (
                    {(event.source_host, event.destination_host) for event in batch.events.events}
                    if vocabulary is not None else set()
                )
                for row_index, event in enumerate(batch.events.events):
                    try:
                        negatives = sampler.sample(
                            event.source_host,
                            event.destination_host,
                            self.negative_count,
                        )
                    except ValueError:
                        continue
                    for negative in negatives:
                        if (event.source_host, negative) in observed_edges:
                            continue
                        negative_destinations.append(negative)
                        negative_rows.append(row_index)
                if negative_rows:
                    negative_events = tuple(
                        batch.events.events[index] for index in negative_rows
                    )
                    event_batch = EventBatch(negative_events)
                    features = batch.features[negative_rows]
                    if history is not None and scaling is not None:
                        mean, std = scaling
                        features = (history.features(event_batch, negative_destinations) - mean) / std
                    negative_batch = ModelBatch(event_batch, features)
                    negative_logits = self._normal_logits(
                        negative_batch,
                        negative_destinations,
                    )
                    loss = loss + F.binary_cross_entropy_with_logits(
                        negative_logits,
                        torch.zeros_like(negative_logits),
                    )
                losses.append(float(loss.detach()))
                pending_losses.append(loss)
                self._observe_training(batch)
                if history is not None:
                    history.observe(batch.events)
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
                    self._detach_memory()
                    if not epoch_complete:
                        optimizer.zero_grad()
            self.training_losses.append(float(np.mean(losses)))
        self.reset_state()
        network.eval()

    def score_before_observe(
        self,
        batch: ModelBatch,
    ) -> NDArray[np.float64]:
        network = self._require_network()
        network.eval()
        with torch.no_grad():
            normal_probability = torch.sigmoid(self._normal_logits(batch))
        return np.asarray(
            1.0 - normal_probability.detach().cpu().numpy(),
            dtype=np.float64,
        )

    def _update_temporal_state(
        self,
        batch: ModelBatch,
        track_gradients: bool,
    ) -> None:
        self._validate_order(batch.timestamp)
        network = self._require_network()
        if track_gradients:
            network.train()
        else:
            network.eval()
        sources, destinations = self._indices(batch)
        source_memory = self._memory_matrix(sources)
        destination_memory = self._memory_matrix(destinations)
        if track_gradients:
            messages = network.messages(
                self._edge_matrix(batch),
                source_memory,
                destination_memory,
                self._time_matrix(sources, destinations, batch.timestamp),
            )
            source_updates = network.memory_updater(messages, source_memory)
            destination_updates = network.memory_updater(
                messages,
                destination_memory,
            )
        else:
            with torch.no_grad():
                messages = network.messages(
                    self._edge_matrix(batch),
                    source_memory,
                    destination_memory,
                    self._time_matrix(sources, destinations, batch.timestamp),
                )
                source_updates = network.memory_updater(messages, source_memory)
                destination_updates = network.memory_updater(
                    messages,
                    destination_memory,
                )
        grouped: dict[int, list[Tensor]] = defaultdict(list)
        for source, destination, source_value, destination_value in zip(
            sources.tolist(),
            destinations.tolist(),
            source_updates,
            destination_updates,
            strict=True,
        ):
            grouped[int(source)].append(
                source_value if track_gradients else source_value.detach()
            )
            grouped[int(destination)].append(
                destination_value
                if track_gradients
                else destination_value.detach()
            )
        if self.use_memory:
            for node, values in grouped.items():
                self.memory[node] = torch.stack(values).mean(dim=0)
        for source, destination in zip(
            sources.tolist(),
            destinations.tolist(),
            strict=True,
        ):
            source_index = int(source)
            destination_index = int(destination)
            self.last_update[source_index] = batch.timestamp
            self.last_update[destination_index] = batch.timestamp
            self.recent_neighbors[source_index].append(destination_index)
            self.recent_neighbors[destination_index].append(source_index)
            self.recent_neighbors[source_index] = self.recent_neighbors[source_index][
                -self.neighbor_limit :
            ]
            self.recent_neighbors[destination_index] = self.recent_neighbors[
                destination_index
            ][-self.neighbor_limit :]
        self.observed_event_ids.extend(batch.events.event_ids)
        self.last_timestamp = batch.timestamp

    def _observe_training(self, batch: ModelBatch) -> None:
        self._update_temporal_state(batch, track_gradients=True)

    def _detach_memory(self) -> None:
        self.memory = {
            node: memory.detach() for node, memory in self.memory.items()
        }

    def observe(self, batch: ModelBatch) -> None:
        self._update_temporal_state(batch, track_gradients=False)

    def reset_state(self) -> None:
        self.memory.clear()
        self.last_update.clear()
        self.recent_neighbors.clear()
        self.observed_event_ids.clear()
        self.last_timestamp = None

    def parameter_fingerprint(self) -> str:
        network = self._require_network()
        digest = hashlib.sha256()
        for name, tensor in sorted(network.state_dict().items()):
            digest.update(name.encode())
            digest.update(tensor.detach().cpu().numpy().tobytes())
        return digest.hexdigest()

    def memory_snapshot(self) -> tuple[object, ...]:
        digest = hashlib.sha256()
        for node, tensor in sorted(self.memory.items()):
            digest.update(str(node).encode())
            digest.update(tensor.detach().cpu().numpy().tobytes())
        return (
            digest.hexdigest(),
            tuple(sorted(self.last_update.items())),
            tuple(
                (node, tuple(neighbours))
                for node, neighbours in sorted(self.recent_neighbors.items())
            ),
            tuple(self.observed_event_ids),
            self.last_timestamp,
        )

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
                "neighbor_limit": self.neighbor_limit,
                "negative_count": self.negative_count,
                "use_time_encoding": self.use_time_encoding,
                "use_memory": self.use_memory,
                "use_edge_features": self.use_edge_features,
                "feature_dim": self.feature_dim,
                "node_to_index": self.node_to_index,
                "model_state": network.state_dict(),
                "memory": self.memory,
                "last_update": self.last_update,
                "recent_neighbors": dict(self.recent_neighbors),
                "observed_event_ids": self.observed_event_ids,
                "last_timestamp": self.last_timestamp,
                "training_losses": self.training_losses,
            },
        )

    @classmethod
    def load(cls, path: Path) -> "TGNScorer":
        payload = load_torch_checkpoint(path)
        if payload.get("kind") != cls.model_name:
            raise ValueError("checkpoint is not a TGN scorer")
        scorer = cls(
            seed=cast(int, payload["seed"]),
            hidden_dim=cast(int, payload["hidden_dim"]),
            epochs=cast(int, payload["epochs"]),
            learning_rate=cast(float, payload["learning_rate"]),
            neighbor_limit=cast(int, payload["neighbor_limit"]),
            negative_count=cast(int, payload.get("negative_count", 1)),
            use_time_encoding=cast(bool, payload["use_time_encoding"]),
            use_memory=cast(bool, payload["use_memory"]),
            use_edge_features=cast(bool, payload["use_edge_features"]),
        )
        scorer.feature_dim = cast(int, payload["feature_dim"])
        scorer.node_to_index = cast(dict[str, int], payload["node_to_index"])
        scorer.network = _TGNNetwork(scorer.feature_dim, scorer.hidden_dim).to(
            scorer.device
        )
        scorer.network.load_state_dict(
            cast(dict[str, Tensor], payload["model_state"])
        )
        scorer.network.eval()
        scorer.memory = {
            int(node): tensor.to(scorer.device)
            for node, tensor in cast(dict[int, Tensor], payload["memory"]).items()
        }
        scorer.last_update = cast(dict[int, int], payload["last_update"])
        scorer.recent_neighbors = defaultdict(
            list,
            cast(dict[int, list[int]], payload["recent_neighbors"]),
        )
        scorer.observed_event_ids = cast(
            list[int],
            payload["observed_event_ids"],
        )
        scorer.last_timestamp = cast(int | None, payload["last_timestamp"])
        scorer.training_losses = cast(list[float], payload["training_losses"])
        return scorer
