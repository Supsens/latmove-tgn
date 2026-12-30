"""Attention-aggregated Temporal Graph Network for authentication-link anomaly scoring.

Phase 1 frozen variant: identical protocol, memory, time encoding, and predictor
to :class:`~latmove_tgn.models.tgn.TGNScorer`; only the neighbour aggregation
changes from an unweighted mean pool to multi-head attention.
"""

from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import cast

import torch
from torch import Tensor, nn

from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.tgn import TGNScorer, _TGNNetwork
from latmove_tgn.training.checkpoint import (
    load_torch_checkpoint,
    save_torch_checkpoint,
)


class _TGAttentionNetwork(_TGNNetwork):
    def __init__(self, feature_dim: int, hidden_dim: int, num_heads: int) -> None:
        super().__init__(feature_dim, hidden_dim)
        if num_heads <= 0 or hidden_dim % num_heads != 0:
            raise ValueError("attention requires num_heads > 0 dividing hidden_dim")
        self.num_heads = num_heads
        self.head_dim = hidden_dim // num_heads
        self.query_projection = nn.Linear(hidden_dim, hidden_dim, bias=False)
        self.key_projection = nn.Linear(hidden_dim, hidden_dim, bias=False)
        self.value_projection = nn.Linear(hidden_dim, hidden_dim, bias=False)

    def attend(self, memories: Tensor, endpoint_memory: Tensor) -> Tensor:
        """Aggregate ``(N, H)`` neighbour memories against an ``(H,)`` endpoint query.

        Each head scores neighbours with a scaled dot product between projected
        memory keys and one slice of the projected endpoint query, softmaxes the
        scores across the neighbour axis, and pools the projected values. With
        equal keys the weights are uniform, so an all-equal neighbourhood pools
        to the projected mean vector.
        """
        key_vectors = (
            self.key_projection(memories)
            .view(-1, self.num_heads, self.head_dim)
            .transpose(0, 1)
        )
        query_vectors = self.query_projection(endpoint_memory).view(
            self.num_heads, 1, self.head_dim
        )
        scores = torch.bmm(query_vectors, key_vectors.transpose(1, 2))
        scores = scores / self.head_dim**0.5
        attention = torch.softmax(scores, dim=2)
        value_vectors = (
            self.value_projection(memories)
            .view(-1, self.num_heads, self.head_dim)
            .transpose(0, 1)
        )
        pooled = torch.bmm(attention, value_vectors)
        return pooled.reshape(self.num_heads * self.head_dim)


class TGAttentionScorer(TGNScorer):
    """Frozen ``tgn_attn``: attention neighbour pooling over the ``tgn`` protocol."""

    model_name = "tgn_attn"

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
        num_heads: int = 2,
        device: str = "cpu",
    ) -> None:
        if num_heads <= 0 or hidden_dim % num_heads != 0:
            raise ValueError(
                "TGN attention requires positive num_heads dividing hidden_dim"
            )
        self.num_heads = num_heads
        super().__init__(
            seed=seed,
            hidden_dim=hidden_dim,
            epochs=epochs,
            learning_rate=learning_rate,
            neighbor_limit=neighbor_limit,
            negative_count=negative_count,
            use_time_encoding=use_time_encoding,
            use_memory=use_memory,
            use_edge_features=use_edge_features,
            device=device,
        )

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
        self.network = _TGAttentionNetwork(
            self.feature_dim,
            self.hidden_dim,
            self.num_heads,
        ).to(self.device)

    def _attention_network(self) -> _TGAttentionNetwork:
        network = self._require_network()
        if not isinstance(network, _TGAttentionNetwork):
            raise RuntimeError("tgn_attn checkpoint loaded without attention modules")
        return network

    def _neighbour_matrix(self, sources: Tensor, destinations: Tensor) -> Tensor:
        network = self._attention_network()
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
                continue
            endpoint_memory = self._node_memory(int(source)) + self._node_memory(
                int(destination)
            )
            rows.append(
                network.attend(
                    torch.stack(
                        [self._node_memory(index) for index in neighbours]
                    ),
                    endpoint_memory,
                )
            )
        return torch.stack(rows)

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
                "num_heads": self.num_heads,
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
    def load(cls, path: Path) -> "TGAttentionScorer":
        payload = load_torch_checkpoint(path)
        if payload.get("kind") != cls.model_name:
            raise ValueError("checkpoint is not a tgn_attn scorer")
        scorer = cls(
            seed=cast(int, payload["seed"]),
            hidden_dim=cast(int, payload["hidden_dim"]),
            epochs=cast(int, payload["epochs"]),
            learning_rate=cast(float, payload["learning_rate"]),
            neighbor_limit=cast(int, payload["neighbor_limit"]),
            negative_count=cast(int, payload.get("negative_count", 1)),
            num_heads=cast(int, payload.get("num_heads", 2)),
            use_time_encoding=cast(bool, payload["use_time_encoding"]),
            use_memory=cast(bool, payload["use_memory"]),
            use_edge_features=cast(bool, payload["use_edge_features"]),
        )
        scorer.feature_dim = cast(int, payload["feature_dim"])
        scorer.node_to_index = cast(dict[str, int], payload["node_to_index"])
        scorer.network = _TGAttentionNetwork(
            scorer.feature_dim,
            scorer.hidden_dim,
            scorer.num_heads,
        ).to(scorer.device)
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
