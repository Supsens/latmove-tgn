"""Static GraphSAGE link-prediction baseline."""

from collections.abc import Sequence
from math import sqrt
from pathlib import Path
from typing import cast

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor, nn
from torch.nn import functional as F
from torch_geometric.nn import SAGEConv

from latmove_tgn.models.base import ModelBatch
from latmove_tgn.training.checkpoint import (
    load_torch_checkpoint,
    save_torch_checkpoint,
)


def _static_negative_pairs(
    directed_edges: Sequence[tuple[int, int]],
    node_indices: Sequence[int],
) -> tuple[tuple[int, int], ...]:
    """Deterministically corrupt destinations without selecting a true edge."""

    true_edges = set(directed_edges)
    negatives: list[tuple[int, int]] = []
    for source, destination in directed_edges:
        candidate = next(
            (
                node
                for node in node_indices
                if node != source
                and node != destination
                and (source, node) not in true_edges
            ),
            0,
        )
        if candidate:
            negatives.append((source, candidate))
    return tuple(negatives)


class _GraphSAGENetwork(nn.Module):
    def __init__(self, node_count: int, hidden_dim: int) -> None:
        super().__init__()
        self.embedding = nn.Embedding(node_count, hidden_dim)
        self.conv1 = SAGEConv(hidden_dim, hidden_dim)
        self.conv2 = SAGEConv(hidden_dim, hidden_dim)

    def forward(self, edge_index: Tensor) -> Tensor:
        hidden = F.relu(self.conv1(self.embedding.weight, edge_index))
        return cast(Tensor, self.conv2(hidden, edge_index))


class GraphSAGELinkScorer:
    """A graph-without-event-order link-prediction baseline."""

    model_name = "graphsage"

    def __init__(
        self,
        seed: int,
        hidden_dim: int = 32,
        epochs: int = 30,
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
        self.network: _GraphSAGENetwork | None = None
        self.edge_index = torch.empty((2, 0), dtype=torch.long)
        self.training_losses: list[float] = []

    def _require_network(self) -> _GraphSAGENetwork:
        if self.network is None:
            raise RuntimeError("GraphSAGELinkScorer must be fitted before scoring")
        return self.network

    def _index(self, node: str) -> int:
        return self.node_to_index.get(node, 0)

    def _link_logits(
        self,
        embeddings: Tensor,
        sources: Tensor,
        destinations: Tensor,
    ) -> Tensor:
        return (
            torch.sum(embeddings[sources] * embeddings[destinations], dim=1)
            / sqrt(self.hidden_dim)
        )

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        if not batches:
            raise ValueError("GraphSAGE training requires at least one batch")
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
        directed_edges = [
            (self._index(event.source_host), self._index(event.destination_host))
            for batch in batches
            for event in batch.events.events
        ]
        reverse_edges = [
            (destination, source) for source, destination in directed_edges
        ]
        graph_edges = [*directed_edges, *reverse_edges]
        self.edge_index = torch.tensor(
            graph_edges,
            dtype=torch.long,
            device=self.device,
        ).T.contiguous()
        self.network = _GraphSAGENetwork(
            len(self.node_to_index) + 1,
            self.hidden_dim,
        ).to(self.device)
        network = self._require_network()
        optimizer = torch.optim.Adam(network.parameters(), lr=self.learning_rate)
        positive_sources = torch.tensor(
            [source for source, _ in directed_edges],
            dtype=torch.long,
            device=self.device,
        )
        positive_destinations = torch.tensor(
            [destination for _, destination in directed_edges],
            dtype=torch.long,
            device=self.device,
        )
        node_indices = tuple(range(1, len(self.node_to_index) + 1))
        negative_pairs = _static_negative_pairs(directed_edges, node_indices)
        negative_sources = torch.tensor(
            [source for source, _ in negative_pairs],
            dtype=torch.long,
            device=self.device,
        )
        negative_destinations = torch.tensor(
            [destination for _, destination in negative_pairs],
            dtype=torch.long,
            device=self.device,
        )

        self.training_losses.clear()
        for _epoch in range(self.epochs):
            network.train()
            embeddings = network(self.edge_index)
            positive_logits = self._link_logits(
                embeddings,
                positive_sources,
                positive_destinations,
            )
            loss = F.binary_cross_entropy_with_logits(
                positive_logits,
                torch.ones_like(positive_logits),
            )
            if negative_pairs:
                negative_logits = self._link_logits(
                    embeddings,
                    negative_sources,
                    negative_destinations,
                )
                loss = loss + F.binary_cross_entropy_with_logits(
                    negative_logits,
                    torch.zeros_like(negative_logits),
                )
            optimizer.zero_grad()
            loss.backward()  # type: ignore[no-untyped-call]
            optimizer.step()
            self.training_losses.append(float(loss.detach()))
        network.eval()

    def score_before_observe(
        self,
        batch: ModelBatch,
    ) -> NDArray[np.float64]:
        network = self._require_network()
        network.eval()
        sources = torch.tensor(
            [self._index(event.source_host) for event in batch.events.events],
            dtype=torch.long,
            device=self.device,
        )
        destinations = torch.tensor(
            [self._index(event.destination_host) for event in batch.events.events],
            dtype=torch.long,
            device=self.device,
        )
        with torch.no_grad():
            embeddings = network(self.edge_index)
            normal_probability = torch.sigmoid(
                self._link_logits(embeddings, sources, destinations)
            )
        return np.asarray(
            1.0 - normal_probability.detach().cpu().numpy(),
            dtype=np.float64,
        )

    def observe(self, batch: ModelBatch) -> None:
        del batch

    def reset_state(self) -> None:
        """The static training graph does not change during replay."""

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
                "node_to_index": self.node_to_index,
                "edge_index": self.edge_index,
                "model_state": network.state_dict(),
                "training_losses": self.training_losses,
            },
        )

    @classmethod
    def load(cls, path: Path) -> "GraphSAGELinkScorer":
        payload = load_torch_checkpoint(path)
        if payload.get("kind") != cls.model_name:
            raise ValueError("checkpoint is not a GraphSAGE scorer")
        scorer = cls(
            seed=cast(int, payload["seed"]),
            hidden_dim=cast(int, payload["hidden_dim"]),
            epochs=cast(int, payload["epochs"]),
            learning_rate=cast(float, payload["learning_rate"]),
        )
        scorer.node_to_index = cast(dict[str, int], payload["node_to_index"])
        scorer.edge_index = cast(Tensor, payload["edge_index"]).to(scorer.device)
        scorer.network = _GraphSAGENetwork(
            len(scorer.node_to_index) + 1,
            scorer.hidden_dim,
        ).to(scorer.device)
        scorer.network.load_state_dict(
            cast(dict[str, Tensor], payload["model_state"])
        )
        scorer.network.eval()
        scorer.training_losses = cast(list[float], payload["training_losses"])
        return scorer
