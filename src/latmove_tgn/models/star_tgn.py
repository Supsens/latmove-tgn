"""STAR-TGN: structure, temporal-attention, and risk-propagating TGN scorer.

Four modules distinguish STAR-TGN from the plain temporal graph network:

* **RPS** (risk propagation state) keeps a deterministic, past-only taint value
  per host that flows along observed authentication edges and decays with time.
  A first-contact edge seeds taint; later hops inherit it. It needs no labels.
* **RSE** (role/structure encoder) embeds a coarse structural role derived from
  each host's past in/out degree, so the model can reason about host position
  without host-name heuristics.
* **TPA** (temporal path attention) replaces mean-pooled neighbour context with
  learned attention over recent neighbours weighted by recency, taint, and role.
* **TIM** (technique-invariant masking) stochastically hides
  technique-identifying feature columns during training so the scorer cannot
  rely on a memorised technique signature.

The scorer obeys the shared ``EventScorer`` contract: every signal is read in
``score_before_observe`` and the state changes only in ``observe``.
"""

import hashlib
import math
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
from latmove_tgn.features.causal_features import FEATURE_INDEX
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.training.checkpoint import (
    load_torch_checkpoint,
    save_torch_checkpoint,
)
from latmove_tgn.training.negative_sampling import TemporalNegativeSampler

ROLE_COUNT = 16
TECHNIQUE_COLUMNS = (
    FEATURE_INDEX["authentication_type_id"],
    FEATURE_INDEX["logon_type_id"],
)


def _bucket(count: int) -> int:
    if count <= 0:
        return 0
    if count <= 2:
        return 1
    if count <= 7:
        return 2
    return 3


class _TimeEncoder(nn.Module):
    def __init__(self, hidden_dim: int) -> None:
        super().__init__()
        self.linear = nn.Linear(1, hidden_dim)

    def forward(self, delta_seconds: Tensor) -> Tensor:
        return torch.cos(self.linear(torch.log1p(delta_seconds)))


class _STARNetwork(nn.Module):
    """Edge, time, role, attention, and predictor heads."""

    def __init__(self, feature_dim: int, hidden_dim: int) -> None:
        super().__init__()
        self.edge_encoder = nn.Sequential(
            nn.Linear(feature_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
        )
        self.time_encoder = _TimeEncoder(hidden_dim)
        self.role_embedding = nn.Embedding(ROLE_COUNT, hidden_dim)
        self.attention = nn.Sequential(
            nn.Linear(3, hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, 1),
        )
        self.risk_projection = nn.Sequential(
            nn.Linear(3, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
        )
        self.risk_head = nn.Linear(3, 1)
        self.predictor = nn.Sequential(
            nn.Linear(hidden_dim * 8, hidden_dim),
            nn.LayerNorm(hidden_dim),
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
        path_context: Tensor,
        source_role: Tensor,
        destination_role: Tensor,
        risk_context: Tensor,
    ) -> Tensor:
        context = torch.cat(
            (
                source_memory,
                destination_memory,
                time_features,
                edge_features,
                path_context,
                source_role,
                destination_role,
                risk_context,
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


class STARTGNScorer:
    """STAR-TGN temporal link predictor with four ablatable modules."""

    model_name = "star_tgn"

    def __init__(
        self,
        seed: int,
        hidden_dim: int = 32,
        epochs: int = 20,
        learning_rate: float = 0.01,
        neighbor_limit: int = 10,
        negative_count: int = 1,
        risk_decay_seconds: float = 1800.0,
        risk_propagate: float = 0.9,
        novelty_seed: float = 1.0,
        technique_mask_probability: float = 0.5,
        use_rps: bool = True,
        use_rse: bool = True,
        use_tpa: bool = True,
        use_tim: bool = True,
        device: str = "cpu",
    ) -> None:
        if (
            hidden_dim <= 0
            or epochs <= 0
            or learning_rate <= 0
            or neighbor_limit <= 0
            or negative_count <= 0
            or risk_decay_seconds <= 0
        ):
            raise ValueError("STAR-TGN dimensions, epochs, rate, and decay must be positive")
        if not 0.0 <= technique_mask_probability <= 1.0:
            raise ValueError("technique mask probability must lie in [0, 1]")
        self.seed = seed
        self.hidden_dim = hidden_dim
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.neighbor_limit = neighbor_limit
        self.negative_count = negative_count
        self.risk_decay_seconds = risk_decay_seconds
        self.risk_propagate = risk_propagate
        self.novelty_seed = novelty_seed
        self.technique_mask_probability = technique_mask_probability
        self.use_rps = use_rps
        self.use_rse = use_rse
        self.use_tpa = use_tpa
        self.use_tim = use_tim
        self.device = torch.device(device)
        self.node_to_index: dict[str, int] = {}
        self.feature_dim = 0
        self.network: _STARNetwork | None = None
        self.memory: dict[int, Tensor] = {}
        self.last_update: dict[int, int] = {}
        self.recent_neighbors: dict[int, list[tuple[int, int]]] = defaultdict(list)
        self.risk: dict[int, float] = {}
        self.risk_time: dict[int, int] = {}
        self.seen_pairs: set[tuple[int, int]] = set()
        self.source_targets: dict[int, set[int]] = defaultdict(set)
        self.destination_sources: dict[int, set[int]] = defaultdict(set)
        self.observed_event_ids: list[int] = []
        self.last_timestamp: int | None = None
        self.training_losses: list[float] = []
        self._mask_generator = torch.Generator(device="cpu")
        self._mask_generator.manual_seed(seed + 991)

    @property
    def ablation_flags(self) -> dict[str, bool]:
        return {
            "risk_propagation_state": self.use_rps,
            "role_structure_encoder": self.use_rse,
            "temporal_path_attention": self.use_tpa,
            "technique_invariant_masking": self.use_tim,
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

    def _require_network(self) -> _STARNetwork:
        if self.network is None:
            raise RuntimeError("STARTGNScorer must be fitted before scoring")
        return self.network

    def _build(self, batches: Sequence[ModelBatch]) -> None:
        if not batches:
            raise ValueError("STAR-TGN training requires at least one batch")
        torch.manual_seed(self.seed)
        nodes = sorted(
            {
                host
                for batch in batches
                for event in batch.events.events
                for host in (event.source_host, event.destination_host)
            }
        )
        self.node_to_index = {node: index for index, node in enumerate(nodes, start=1)}
        self.feature_dim = batches[0].features.shape[1]
        if any(batch.features.shape[1] != self.feature_dim for batch in batches):
            raise ValueError("all STAR-TGN batches must share one feature dimension")
        self.network = _STARNetwork(self.feature_dim, self.hidden_dim).to(self.device)

    def _index(self, node: str) -> int:
        index = self.node_to_index.get(node)
        if index is None:
            index = len(self.node_to_index) + 1
            self.node_to_index[node] = index
        return index

    def _zero(self) -> Tensor:
        return torch.zeros(self.hidden_dim, dtype=torch.float32, device=self.device)

    def _zero_rows(self, count: int) -> Tensor:
        return torch.zeros(
            (count, self.hidden_dim),
            dtype=torch.float32,
            device=self.device,
        )

    def _node_memory(self, index: int) -> Tensor:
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

    def _role_code(self, index: int) -> int:
        if not self.use_rse:
            return 0
        out_level = _bucket(len(self.source_targets.get(index, ())))
        in_level = _bucket(len(self.destination_sources.get(index, ())))
        return out_level * 4 + in_level

    def _role_matrix(self, indices: Tensor) -> Tensor:
        if not self.use_rse:
            return self._zero_rows(len(indices))
        codes = torch.tensor(
            [self._role_code(int(index)) for index in indices.tolist()],
            dtype=torch.long,
            device=self.device,
        )
        return cast(Tensor, self._require_network().role_embedding(codes))

    def _decayed_risk(self, index: int, timestamp: int) -> float:
        if not self.use_rps:
            return 0.0
        value = self.risk.get(index, 0.0)
        if value <= 0.0:
            return 0.0
        elapsed = max(0, timestamp - self.risk_time.get(index, timestamp))
        return value * math.exp(-elapsed / self.risk_decay_seconds)

    def _risk_raw(self, sources: Tensor, destinations: Tensor, timestamp: int) -> Tensor:
        if not self.use_rps:
            return torch.zeros(
                (len(sources), 3),
                dtype=torch.float32,
                device=self.device,
            )
        rows = []
        for source, destination in zip(
            sources.tolist(),
            destinations.tolist(),
            strict=True,
        ):
            source_index = int(source)
            destination_index = int(destination)
            novelty = 0.0 if (source_index, destination_index) in self.seen_pairs else 1.0
            rows.append(
                [
                    self._decayed_risk(source_index, timestamp),
                    self._decayed_risk(destination_index, timestamp),
                    novelty,
                ]
            )
        return torch.tensor(rows, dtype=torch.float32, device=self.device)

    def _path_matrix(self, sources: Tensor, destinations: Tensor, timestamp: int) -> Tensor:
        if not self.memory:
            return self._zero_rows(len(sources))
        network = self._require_network()
        rows: list[Tensor] = []
        for source, destination in zip(
            sources.tolist(),
            destinations.tolist(),
            strict=True,
        ):
            candidates = (
                self.recent_neighbors.get(int(source), [])
                + self.recent_neighbors.get(int(destination), [])
            )[-self.neighbor_limit :]
            if not candidates:
                rows.append(self._zero())
                continue
            memories = torch.stack([self._node_memory(index) for index, _ in candidates])
            if not self.use_tpa:
                rows.append(memories.mean(dim=0))
                continue
            attention_inputs = torch.tensor(
                [
                    [
                        math.log1p(max(0, timestamp - event_time)) / 10.0,
                        self._decayed_risk(index, timestamp),
                        self._role_code(index) / 15.0,
                    ]
                    for index, event_time in candidates
                ],
                dtype=torch.float32,
                device=self.device,
            )
            weights = torch.softmax(
                cast(Tensor, network.attention(attention_inputs)).squeeze(1),
                dim=0,
            )
            rows.append((weights.unsqueeze(1) * memories).sum(dim=0))
        return torch.stack(rows)

    def _edge_matrix(self, batch: ModelBatch, mask_technique: bool) -> Tensor:
        features = batch.features
        if mask_technique:
            features = features.copy()
            for column in TECHNIQUE_COLUMNS:
                if column < features.shape[1]:
                    features[:, column] = 0.0
        return cast(
            Tensor,
            self._require_network().edge_encoder(
                torch.as_tensor(features, dtype=torch.float32, device=self.device)
            ),
        )

    def _validate_order(self, timestamp: int) -> None:
        if self.last_timestamp is not None and timestamp < self.last_timestamp:
            raise ValueError(
                f"STAR-TGN batch is out of order: {timestamp} follows {self.last_timestamp}"
            )

    def _should_mask(self) -> bool:
        if not self.use_tim or self.technique_mask_probability <= 0.0:
            return False
        draw = torch.rand(1, generator=self._mask_generator).item()
        return draw < self.technique_mask_probability

    def _normal_logits(
        self,
        batch: ModelBatch,
        destinations: Sequence[str] | None = None,
        mask_technique: bool = False,
    ) -> Tensor:
        self._validate_order(batch.timestamp)
        sources, destination_indices = self._indices(batch, destinations)
        network = self._require_network()
        risk_raw = self._risk_raw(sources, destination_indices, batch.timestamp)
        if self.use_rps:
            risk_context = cast(Tensor, network.risk_projection(risk_raw))
            risk_logit = cast(Tensor, network.risk_head(risk_raw)).squeeze(1)
        else:
            risk_context = self._zero_rows(len(sources))
            risk_logit = torch.zeros(len(sources), device=self.device)
        return network.score_logits(
            self._edge_matrix(batch, mask_technique),
            self._memory_matrix(sources),
            self._memory_matrix(destination_indices),
            self._time_matrix(sources, destination_indices, batch.timestamp),
            self._path_matrix(sources, destination_indices, batch.timestamp),
            self._role_matrix(sources),
            self._role_matrix(destination_indices),
            risk_context,
        ) + risk_logit

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        self._build(batches)
        network = self._require_network()
        optimizer = torch.optim.Adam(network.parameters(), lr=self.learning_rate)
        self.training_losses.clear()
        for epoch in range(self.epochs):
            self.reset_state()
            sampler = TemporalNegativeSampler(self.seed + epoch)
            losses: list[float] = []
            pending_losses: list[Tensor] = []
            optimizer.zero_grad()
            for batch_index, batch in enumerate(batches):
                network.train()
                mask_technique = self._should_mask()
                positive_logits = self._normal_logits(
                    batch,
                    mask_technique=mask_technique,
                )
                loss = F.binary_cross_entropy_with_logits(
                    positive_logits,
                    torch.ones_like(positive_logits),
                )
                negative_destinations: list[str] = []
                negative_rows: list[int] = []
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
                        negative_destinations.append(negative)
                        negative_rows.append(row_index)
                if negative_rows:
                    negative_events = tuple(
                        batch.events.events[index] for index in negative_rows
                    )
                    negative_batch = ModelBatch(
                        EventBatch(negative_events),
                        batch.features[negative_rows],
                    )
                    negative_logits = self._normal_logits(
                        negative_batch,
                        negative_destinations,
                        mask_technique=mask_technique,
                    )
                    loss = loss + F.binary_cross_entropy_with_logits(
                        negative_logits,
                        torch.zeros_like(negative_logits),
                    )
                losses.append(float(loss.detach()))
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

    def event_risk(self, batch: ModelBatch) -> NDArray[np.float64]:
        """Read per-row ``(source_risk, destination_risk, novelty)`` pre-observe.

        This is the same past-only RPS signal the scorer consumes in
        ``score_before_observe``; it never mutates temporal state beyond the
        node registry growth shared by scoring.
        """

        self._require_network()
        self._validate_order(batch.timestamp)
        sources, destination_indices = self._indices(batch)
        raw = self._risk_raw(sources, destination_indices, batch.timestamp)
        return np.asarray(raw.detach().cpu().numpy(), dtype=np.float64)

    def host_risk(self) -> dict[str, dict[str, float | int | None]]:
        """Return the current stored RPS taint per known host name."""

        index_to_node = {index: node for node, index in self.node_to_index.items()}
        snapshot: dict[str, dict[str, float | int | None]] = {}
        for index, node in sorted(index_to_node.items()):
            snapshot[node] = {
                "risk": float(self.risk.get(index, 0.0)),
                "updated_at": self.risk_time.get(index),
            }
        return snapshot

    def _update_risk(self, batch: ModelBatch) -> None:
        for event in batch.events.events:
            source = self._index(event.source_host)
            destination = self._index(event.destination_host)
            timestamp = batch.timestamp
            source_risk = self._decayed_risk(source, timestamp)
            destination_risk = self._decayed_risk(destination, timestamp)
            novelty = 0.0 if (source, destination) in self.seen_pairs else 1.0
            propagated = self.risk_propagate * source_risk + self.novelty_seed * novelty
            self.risk[destination] = min(1.0, max(destination_risk, propagated))
            self.risk_time[destination] = timestamp
            self.risk[source] = min(1.0, source_risk)
            self.risk_time[source] = timestamp
            self.seen_pairs.add((source, destination))
            self.source_targets[source].add(destination)
            self.destination_sources[destination].add(source)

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
                self._edge_matrix(batch, mask_technique=False),
                source_memory,
                destination_memory,
                self._time_matrix(sources, destinations, batch.timestamp),
            )
            source_updates = network.memory_updater(messages, source_memory)
            destination_updates = network.memory_updater(messages, destination_memory)
        else:
            with torch.no_grad():
                messages = network.messages(
                    self._edge_matrix(batch, mask_technique=False),
                    source_memory,
                    destination_memory,
                    self._time_matrix(sources, destinations, batch.timestamp),
                )
                source_updates = network.memory_updater(messages, source_memory)
                destination_updates = network.memory_updater(messages, destination_memory)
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
                destination_value if track_gradients else destination_value.detach()
            )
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
            self.recent_neighbors[source_index].append(
                (destination_index, batch.timestamp)
            )
            self.recent_neighbors[destination_index].append(
                (source_index, batch.timestamp)
            )
            self.recent_neighbors[source_index] = self.recent_neighbors[source_index][
                -self.neighbor_limit :
            ]
            self.recent_neighbors[destination_index] = self.recent_neighbors[
                destination_index
            ][-self.neighbor_limit :]
        self._update_risk(batch)
        self.observed_event_ids.extend(batch.events.event_ids)
        self.last_timestamp = batch.timestamp

    def _observe_training(self, batch: ModelBatch) -> None:
        self._update_temporal_state(batch, track_gradients=True)

    def _detach_memory(self) -> None:
        self.memory = {node: memory.detach() for node, memory in self.memory.items()}

    def observe(self, batch: ModelBatch) -> None:
        self._update_temporal_state(batch, track_gradients=False)

    def reset_state(self) -> None:
        self.memory.clear()
        self.last_update.clear()
        self.recent_neighbors.clear()
        self.risk.clear()
        self.risk_time.clear()
        self.seen_pairs.clear()
        self.source_targets.clear()
        self.destination_sources.clear()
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
        risk_digest = hashlib.sha256()
        for node, value in sorted(self.risk.items()):
            risk_digest.update(f"{node}:{value:.12f}".encode())
        return (
            digest.hexdigest(),
            risk_digest.hexdigest(),
            tuple(sorted(self.last_update.items())),
            tuple(sorted(self.seen_pairs)),
            tuple(self.observed_event_ids),
            self.last_timestamp,
        )

    def save(self, path: Path) -> None:
        network = self._require_network()
        node_count = len(self.node_to_index)
        risk_values = torch.zeros(node_count + 1, dtype=torch.float64)
        risk_times = torch.zeros(node_count + 1, dtype=torch.int64)
        for node, value in self.risk.items():
            risk_values[node] = value
        for node, value in self.risk_time.items():
            risk_times[node] = value
        neighbour_rows = [
            (node, neighbour, event_time)
            for node, neighbours in self.recent_neighbors.items()
            for neighbour, event_time in neighbours
        ]
        neighbours = (
            torch.tensor(neighbour_rows, dtype=torch.int64)
            if neighbour_rows
            else torch.zeros((0, 3), dtype=torch.int64)
        )
        pairs = (
            torch.tensor(sorted(self.seen_pairs), dtype=torch.int64)
            if self.seen_pairs
            else torch.zeros((0, 2), dtype=torch.int64)
        )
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
                "risk_decay_seconds": self.risk_decay_seconds,
                "risk_propagate": self.risk_propagate,
                "novelty_seed": self.novelty_seed,
                "technique_mask_probability": self.technique_mask_probability,
                "use_rps": self.use_rps,
                "use_rse": self.use_rse,
                "use_tpa": self.use_tpa,
                "use_tim": self.use_tim,
                "feature_dim": self.feature_dim,
                "node_to_index": self.node_to_index,
                "model_state": network.state_dict(),
                "memory": self.memory,
                "last_update": self.last_update,
                "neighbours": neighbours,
                "risk_values": risk_values,
                "risk_time": risk_times,
                "pairs": pairs,
                "observed_event_ids": self.observed_event_ids,
                "last_timestamp": self.last_timestamp,
                "training_losses": self.training_losses,
            },
        )

    @classmethod
    def load(cls, path: Path) -> "STARTGNScorer":
        payload = load_torch_checkpoint(path)
        if payload.get("kind") != cls.model_name:
            raise ValueError("checkpoint is not a STAR-TGN scorer")
        scorer = cls(
            seed=cast(int, payload["seed"]),
            hidden_dim=cast(int, payload["hidden_dim"]),
            epochs=cast(int, payload["epochs"]),
            learning_rate=cast(float, payload["learning_rate"]),
            neighbor_limit=cast(int, payload["neighbor_limit"]),
            negative_count=cast(int, payload.get("negative_count", 1)),
            risk_decay_seconds=cast(float, payload["risk_decay_seconds"]),
            risk_propagate=cast(float, payload["risk_propagate"]),
            novelty_seed=cast(float, payload["novelty_seed"]),
            technique_mask_probability=cast(float, payload["technique_mask_probability"]),
            use_rps=cast(bool, payload["use_rps"]),
            use_rse=cast(bool, payload["use_rse"]),
            use_tpa=cast(bool, payload["use_tpa"]),
            use_tim=cast(bool, payload["use_tim"]),
        )
        scorer.feature_dim = cast(int, payload["feature_dim"])
        scorer.node_to_index = cast(dict[str, int], payload["node_to_index"])
        scorer.network = _STARNetwork(scorer.feature_dim, scorer.hidden_dim).to(
            scorer.device
        )
        scorer.network.load_state_dict(cast(dict[str, Tensor], payload["model_state"]))
        scorer.network.eval()
        scorer.memory = {
            int(node): tensor.to(scorer.device)
            for node, tensor in cast(dict[int, Tensor], payload["memory"]).items()
        }
        scorer.last_update = cast(dict[int, int], payload["last_update"])
        neighbours = cast(Tensor, payload["neighbours"])
        scorer.recent_neighbors = defaultdict(list)
        for node, neighbour, event_time in neighbours.tolist():
            scorer.recent_neighbors[int(node)].append(
                (int(neighbour), int(event_time))
            )
        risk_values = cast(Tensor, payload["risk_values"])
        risk_times = cast(Tensor, payload["risk_time"])
        scorer.risk = {
            index: float(risk_values[index])
            for index in range(len(risk_values))
            if float(risk_values[index]) > 0.0
        }
        scorer.risk_time = {
            index: int(risk_times[index])
            for index in range(len(risk_times))
            if float(risk_times[index]) > 0.0
        }
        pairs = cast(Tensor, payload["pairs"])
        scorer.seen_pairs = set()
        scorer.source_targets = defaultdict(set)
        scorer.destination_sources = defaultdict(set)
        for source, destination in pairs.tolist():
            scorer.seen_pairs.add((int(source), int(destination)))
            scorer.source_targets[int(source)].add(int(destination))
            scorer.destination_sources[int(destination)].add(int(source))
        scorer.observed_event_ids = cast(list[int], payload["observed_event_ids"])
        scorer.last_timestamp = cast(int | None, payload["last_timestamp"])
        scorer.training_losses = cast(list[float], payload["training_losses"])
        return scorer
