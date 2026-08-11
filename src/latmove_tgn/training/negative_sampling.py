"""Temporal negative sampling without future-node leakage."""

from collections.abc import Iterable

import torch


class TemporalNegativeSampler:
    """Sample destinations from nodes observed before the current batch."""

    def __init__(self, seed: int, exclude_self_loops: bool = True) -> None:
        self.exclude_self_loops = exclude_self_loops
        self.generator = torch.Generator(device="cpu")
        self.generator.manual_seed(seed)
        self.seen_nodes: set[str] = set()

    def observe_nodes(self, nodes: Iterable[str]) -> None:
        self.seen_nodes.update(nodes)

    def sample(
        self,
        source: str,
        true_destination: str,
        count: int,
    ) -> tuple[str, ...]:
        if count <= 0:
            raise ValueError("negative sample count must be positive")
        candidates = sorted(
            node
            for node in self.seen_nodes
            if node != true_destination
            and (not self.exclude_self_loops or node != source)
        )
        if not candidates:
            raise ValueError("no eligible negative destinations are visible")
        indices = torch.randint(
            low=0,
            high=len(candidates),
            size=(count,),
            generator=self.generator,
        )
        return tuple(candidates[int(index)] for index in indices)
