"""Dataset adapter protocol."""

from typing import Protocol

from latmove_tgn.contracts import GroundTruthPath


class DatasetAdapter(Protocol):
    def ground_truth_paths(self) -> tuple[GroundTruthPath, ...]: ...
