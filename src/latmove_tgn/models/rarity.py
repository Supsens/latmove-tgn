"""Transparent host-pair rarity baseline."""

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from latmove_tgn.models.base import ModelBatch


class PairRarityScorer:
    """Score a pair by the inverse of its previous observation count."""

    model_name = "rarity"

    def __init__(self) -> None:
        self.pair_counts: Counter[tuple[str, str]] = Counter()

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        self.reset_state()
        for batch in batches:
            self.observe(batch)

    def score_before_observe(
        self,
        batch: ModelBatch,
    ) -> NDArray[np.float64]:
        return np.asarray(
            [
                1.0
                / (
                    1.0
                    + self.pair_counts[
                        (event.source_host, event.destination_host)
                    ]
                )
                for event in batch.events.events
            ],
            dtype=np.float64,
        )

    def observe(self, batch: ModelBatch) -> None:
        for event in batch.events.events:
            self.pair_counts[(event.source_host, event.destination_host)] += 1

    def reset_state(self) -> None:
        self.pair_counts.clear()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"source": source, "destination": destination, "count": count}
            for (source, destination), count in sorted(self.pair_counts.items())
        ]
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "PairRarityScorer":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("rarity checkpoint must contain a list")
        scorer = cls()
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("rarity checkpoint contains an invalid row")
            source = item.get("source")
            destination = item.get("destination")
            count = item.get("count")
            if (
                not isinstance(source, str)
                or not isinstance(destination, str)
                or not isinstance(count, int)
                or count < 0
            ):
                raise ValueError("rarity checkpoint contains invalid values")
            scorer.pair_counts[(source, destination)] = count
        return scorer
