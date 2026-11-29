"""Plausible-path hard negatives for temporal link prediction.

Uniform destination sampling yields trivially separable negatives on sparse
authentication graphs. This sampler keeps uniform sampling as the fallback but
draws a configurable share of negatives from two-hop shapes around the source:
nodes that share a midpoint with the source (``source -> mid <- other``) or are
one further hop away (``source -> mid -> other``). Those look like real lateral
movement but are not the observed edge, which forces the scorer to learn path
structure instead of "this pair looks unusual".

Leakage rules match :class:`TemporalNegativeSampler`: candidates must be
visible before the current batch, never the true destination, never the source,
and never an already observed directed edge from the source.
"""

from collections import defaultdict
from collections.abc import Iterable

import torch


class PlausibleNegativeSampler:
    """Uniform fallback plus two-hop plausible-path negatives."""

    def __init__(self, seed: int, hard_rate: float = 0.5) -> None:
        if not 0.0 <= hard_rate <= 1.0:
            raise ValueError("hard negative rate must lie in [0, 1]")
        self.hard_rate = hard_rate
        self.generator = torch.Generator(device="cpu")
        self.generator.manual_seed(seed)
        self.seen_nodes: set[str] = set()
        self.seen_edges: set[tuple[str, str]] = set()
        self.forward: dict[str, set[str]] = defaultdict(set)
        self.backward: dict[str, set[str]] = defaultdict(set)

    def observe_edges(self, edges: Iterable[tuple[str, str]]) -> None:
        """Atomically expose a complete batch of directed edges and endpoints."""

        edge_batch = tuple(edges)
        nodes = {
            node
            for source, destination in edge_batch
            for node in (source, destination)
        }
        self.seen_nodes.update(nodes)
        for source, destination in edge_batch:
            self.seen_edges.add((source, destination))
            self.forward[source].add(destination)
            self.backward[destination].add(source)

    def _eligible(
        self,
        source: str,
        true_destination: str,
        candidate: str,
    ) -> bool:
        return (
            candidate != true_destination
            and candidate != source
            and (source, candidate) not in self.seen_edges
        )

    def _uniform_candidates(self, source: str, true_destination: str) -> list[str]:
        return sorted(
            node
            for node in self.seen_nodes
            if self._eligible(source, true_destination, node)
        )

    def _hard_candidates(self, source: str, true_destination: str) -> list[str]:
        pool: set[str] = set()
        for midpoint in self.forward.get(source, ()):
            pool.update(self.backward.get(midpoint, ()))
            pool.update(self.forward.get(midpoint, ()))
        return sorted(
            node
            for node in pool
            if node in self.seen_nodes
            and self._eligible(source, true_destination, node)
        )

    def sample(
        self,
        source: str,
        true_destination: str,
        count: int,
    ) -> tuple[str, ...]:
        if count <= 0:
            raise ValueError("negative sample count must be positive")
        uniform = self._uniform_candidates(source, true_destination)
        hard = (
            self._hard_candidates(source, true_destination)
            if self.hard_rate > 0.0
            else []
        )
        if not uniform and not hard:
            raise ValueError("no eligible negative destinations are visible")
        chosen: list[str] = []
        for _ in range(count):
            use_hard = hard and torch.rand(1, generator=self.generator).item() < self.hard_rate
            pool = hard if use_hard else uniform or hard
            index = int(
                torch.randint(
                    0,
                    len(pool),
                    (1,),
                    generator=self.generator,
                )
            )
            chosen.append(pool[index])
        return tuple(chosen)
