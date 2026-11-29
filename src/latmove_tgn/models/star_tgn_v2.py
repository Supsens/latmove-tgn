"""STAR-TGN v2: hard negatives, gradient-reversal technique invariance, risk gate.

Phase 2 frozen variant of :class:`~latmove_tgn.models.star_tgn.STARTGNScorer`.
Three upgrades, each independently ablatable:

* **Hard negatives** replace a configurable share of uniform destination
  samples with two-hop plausible-path negatives
  (:class:`~latmove_tgn.training.hard_negative_sampling.PlausibleNegativeSampler`),
  attacking the extreme class imbalance where uniform negatives are trivially
  separable.
* **GRL-TIM** keeps the technique-identifying columns masked stochastically for
  the main score path (as in v1) and adds an auxiliary technique-regression
  head behind a gradient-reversal layer, so the edge encoder is penalized for
  retaining a memorised technique signature.
* **Risk gate** fuses the neural anomaly probability with the past-only RPS
  taint through one learned scalar gate
  (``p = 1 - (1 - p_neural) * (1 - gate * max(source_risk, destination_risk))``).
  With the gate near zero the score equals v1; the validation-only threshold
  protocol is unchanged.

The scorer obeys the shared ``EventScorer`` contract; state changes only in
``observe`` and every signal read during scoring is past-only.
"""

from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as F

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.star_tgn import TECHNIQUE_COLUMNS, STARTGNScorer, _STARNetwork
from latmove_tgn.training.checkpoint import (
    load_torch_checkpoint,
    save_torch_checkpoint,
)
from latmove_tgn.training.hard_negative_sampling import PlausibleNegativeSampler


class _GradientReversal(torch.autograd.Function):
    """Identity forward; scaled sign-flipped gradient backward (DANN layer)."""

    @staticmethod
    def forward(ctx: Any, inputs: Tensor, coefficient: float) -> Tensor:
        ctx.coefficient = coefficient
        return inputs.clone()

    @staticmethod
    def backward(ctx: Any, gradient: Tensor) -> tuple[Tensor, None]:
        return -ctx.coefficient * gradient, None


class _STARV2Network(_STARNetwork):
    def __init__(self, feature_dim: int, hidden_dim: int) -> None:
        super().__init__(feature_dim, hidden_dim)
        self.technique_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, len(TECHNIQUE_COLUMNS)),
        )
        self.risk_gate_raw = nn.Parameter(torch.tensor(-2.0))


class STARTGNV2Scorer(STARTGNScorer):
    """Frozen ``star_tgn_v2``: STAR-TGN plus the three Phase 2 mechanisms."""

    model_name = "star_tgn_v2"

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
        hard_negative_rate: float = 0.5,
        grl_weight: float = 0.1,
        grl_lambda_max: float = 1.0,
        use_grl: bool = True,
        use_risk_gate: bool = True,
        use_rps: bool = True,
        use_rse: bool = True,
        use_tpa: bool = True,
        use_tim: bool = True,
        device: str = "cpu",
    ) -> None:
        if not 0.0 <= hard_negative_rate <= 1.0:
            raise ValueError("hard negative rate must lie in [0, 1]")
        if grl_weight < 0.0 or grl_lambda_max < 0.0:
            raise ValueError("GRL weight and lambda must be non-negative")
        self.hard_negative_rate = hard_negative_rate
        self.grl_weight = grl_weight
        self.grl_lambda_max = grl_lambda_max
        self.use_grl = use_grl
        self.use_risk_gate = use_risk_gate
        super().__init__(
            seed=seed,
            hidden_dim=hidden_dim,
            epochs=epochs,
            learning_rate=learning_rate,
            neighbor_limit=neighbor_limit,
            negative_count=negative_count,
            risk_decay_seconds=risk_decay_seconds,
            risk_propagate=risk_propagate,
            novelty_seed=novelty_seed,
            technique_mask_probability=technique_mask_probability,
            use_rps=use_rps,
            use_rse=use_rse,
            use_tpa=use_tpa,
            use_tim=use_tim,
            device=device,
        )

    @property
    def ablation_flags(self) -> dict[str, bool]:
        flags = super().ablation_flags
        flags.update(
            {
                "hard_negatives": self.hard_negative_rate > 0.0,
                "gradient_reversal_technique_invariance": self.use_grl,
                "risk_gate": self.use_risk_gate,
            }
        )
        return flags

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
        self.network = _STARV2Network(self.feature_dim, self.hidden_dim).to(self.device)

    def _v2_network(self) -> _STARV2Network:
        network = self._require_network()
        if not isinstance(network, _STARV2Network):
            raise RuntimeError("star_tgn_v2 checkpoint loaded without v2 modules")
        return network

    def _grl_lambda(self, epoch: int) -> float:
        if self.epochs <= 1:
            return self.grl_lambda_max
        return self.grl_lambda_max * epoch / (self.epochs - 1)

    def _normal_logits(
        self,
        batch: ModelBatch,
        destinations: Sequence[str] | None = None,
        mask_technique: bool = False,
    ) -> Tensor:
        logits = super()._normal_logits(batch, destinations, mask_technique)
        if not self.use_risk_gate:
            return logits
        network = self._v2_network()
        sources, destination_indices = self._indices(batch, destinations)
        risk_raw = self._risk_raw(sources, destination_indices, batch.timestamp)
        signal = torch.maximum(risk_raw[:, 0], risk_raw[:, 1])
        gate = torch.sigmoid(network.risk_gate_raw)
        anomaly = 1.0 - torch.sigmoid(logits)
        fused = 1.0 - (1.0 - anomaly) * (1.0 - gate * signal)
        fused = torch.clamp(fused, min=1e-6, max=1.0 - 1e-6)
        normal = 1.0 - fused
        return torch.log(normal) - torch.log1p(-normal)

    def _technique_loss(self, batch: ModelBatch, epoch: int) -> Tensor | None:
        if not self.use_grl or self.feature_dim <= max(TECHNIQUE_COLUMNS):
            return None
        network = self._v2_network()
        features = torch.as_tensor(
            batch.features,
            dtype=torch.float32,
            device=self.device,
        )
        targets = features[:, list(TECHNIQUE_COLUMNS)]
        representations = network.edge_encoder(features)
        reversed_representations = _GradientReversal.apply(  # type: ignore[no-untyped-call]
            representations,
            self._grl_lambda(epoch),
        )
        predictions = network.technique_head(reversed_representations)
        return F.mse_loss(predictions, targets)

    def fit(self, batches: Sequence[ModelBatch]) -> None:
        self._build(batches)
        network = self._require_network()
        optimizer = torch.optim.Adam(network.parameters(), lr=self.learning_rate)
        self.training_losses.clear()
        for epoch in range(self.epochs):
            self.reset_state()
            sampler = PlausibleNegativeSampler(
                self.seed + epoch,
                self.hard_negative_rate,
            )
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
                technique_loss = self._technique_loss(batch, epoch)
                if technique_loss is not None:
                    loss = loss + self.grl_weight * technique_loss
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
                "hard_negative_rate": self.hard_negative_rate,
                "grl_weight": self.grl_weight,
                "grl_lambda_max": self.grl_lambda_max,
                "use_grl": self.use_grl,
                "use_risk_gate": self.use_risk_gate,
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
    def load(cls, path: Path) -> "STARTGNV2Scorer":
        payload = load_torch_checkpoint(path)
        if payload.get("kind") != cls.model_name:
            raise ValueError("checkpoint is not a star_tgn_v2 scorer")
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
            hard_negative_rate=cast(float, payload["hard_negative_rate"]),
            grl_weight=cast(float, payload["grl_weight"]),
            grl_lambda_max=cast(float, payload["grl_lambda_max"]),
            use_grl=cast(bool, payload["use_grl"]),
            use_risk_gate=cast(bool, payload["use_risk_gate"]),
            use_rps=cast(bool, payload["use_rps"]),
            use_rse=cast(bool, payload["use_rse"]),
            use_tpa=cast(bool, payload["use_tpa"]),
            use_tim=cast(bool, payload["use_tim"]),
        )
        scorer.feature_dim = cast(int, payload["feature_dim"])
        scorer.node_to_index = cast(dict[str, int], payload["node_to_index"])
        scorer.network = _STARV2Network(scorer.feature_dim, scorer.hidden_dim).to(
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
