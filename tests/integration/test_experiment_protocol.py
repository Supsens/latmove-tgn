from pathlib import Path

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.evaluation.evaluator import execute_protocol
from latmove_tgn.models.base import ModelBatch


class ProtocolSpy:
    model_name = "protocol_spy"

    def __init__(self) -> None:
        self.fit_ids: list[int] = []
        self.score_ids: list[int] = []
        self.labels_seen: list[int] = []
        self.observed_ids: list[int] = []

    def fit(self, batches) -> None:
        self.fit_ids = [
            event.event_id
            for batch in batches
            for event in batch.events.events
        ]
        self.labels_seen.extend(
            event.label
            for batch in batches
            for event in batch.events.events
        )

    def score_before_observe(self, batch: ModelBatch) -> np.ndarray:
        self.score_ids.extend(batch.events.event_ids)
        self.labels_seen.extend(event.label for event in batch.events.events)
        return np.full(len(batch.events.events), 0.9)

    def observe(self, batch: ModelBatch) -> None:
        self.observed_ids.extend(batch.events.event_ids)
        self.labels_seen.extend(event.label for event in batch.events.events)

    def reset_state(self) -> None:
        self.observed_ids.clear()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("spy", encoding="utf-8")

    def parameter_fingerprint(self) -> str:
        return "unchanged"


def batch(event_id: int, timestamp: int, label: int) -> ModelBatch:
    event = AuthEvent(
        event_id,
        timestamp,
        "U1",
        f"C{event_id}",
        f"C{event_id + 1}",
        "NTLM",
        "Network",
        True,
        label,
    )
    return ModelBatch(EventBatch((event,)), np.zeros((1, 2)))


def test_protocol_isolates_train_validation_and_test_labels(tmp_path: Path) -> None:
    scorer = ProtocolSpy()
    result = execute_protocol(
        scorer=scorer,
        train_batches=(batch(1, 10, 0),),
        validation_batches=(batch(2, 20, 0),),
        test_batches=(batch(3, 30, 1),),
        alert_budget_per_million=100_000,
        checkpoint_path=tmp_path / "checkpoint" / "spy.txt",
    )
    assert scorer.fit_ids == [1]
    assert scorer.score_ids == [2, 3]
    assert set(scorer.labels_seen) == {0}
    assert result.test_scores.tolist() == [0.9]
    assert result.event_metrics.tp == 0
    assert result.alert_threshold_rule.target_alert_count == 0
    assert result.alert_threshold_rule.achieved_alert_count == 0
    assert result.alert_threshold_rule.achieved_validation_alerts_per_million == 0.0
    assert result.alert_threshold_rule.threshold == 1.0
    assert result.alert_threshold_rule.threshold_semantics == "strict"
