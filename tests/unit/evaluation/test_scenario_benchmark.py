from pathlib import Path

import numpy as np

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.evaluation.scenario_benchmark import collect_risk_trail
from latmove_tgn.models.base import ModelBatch

FEATURE_DIM = 3


def _batch(
    event_id: int,
    timestamp: int,
    source: str,
    destination: str,
) -> ModelBatch:
    event = AuthEvent(
        event_id=event_id,
        timestamp=timestamp,
        source_user="U1",
        source_host=source,
        destination_host=destination,
        authentication_type="NTLM",
        logon_type="Network",
        success=True,
        label=1,
    )
    return ModelBatch(
        EventBatch((event,)), np.zeros((1, FEATURE_DIM), dtype=np.float64)
    )


class _RiskStub:
    model_name = "stub"

    def __init__(self) -> None:
        self.observed: list[int] = []

    def fit(self, batches: object) -> None:
        del batches

    def score_before_observe(self, batch: ModelBatch) -> np.ndarray:
        return np.full(len(batch.events.events), 0.7)

    def event_risk(self, batch: ModelBatch) -> np.ndarray:
        return np.array([[0.5, 0.0, 1.0]] * len(batch.events.events))

    def host_risk(self) -> dict[str, dict[str, float | int | None]]:
        return {"C2": {"risk": 1.0, "updated_at": 2}}

    def observe(self, batch: ModelBatch) -> None:
        self.observed.append(batch.timestamp)

    def reset_state(self) -> None:
        self.observed.clear()

    def save(self, path: Path) -> None:
        del path


def test_collect_risk_trail_supported_scorer() -> None:
    scorer = _RiskStub()
    context = (_batch(0, 1, "C1", "C2"),)
    test = (_batch(1, 2, "C2", "C3"),)
    trail = collect_risk_trail(scorer, context, test, {"ac-a": 0, "ac-b": 1})
    assert trail["supported"] is True
    rows = trail["events"]
    assert isinstance(rows, list) and len(rows) == 1
    row = rows[0]
    assert isinstance(row, dict)
    assert row["event_id"] == "ac-b"
    assert row["timestamp"] == 2
    assert row["source"] == "C2"
    assert row["score"] == 0.7
    assert row["source_risk"] == 0.5
    assert row["novelty"] == 1.0
    assert trail["hosts"] == {"C2": {"risk": 1.0, "updated_at": 2}}
    assert scorer.observed == [1, 2]


def test_collect_risk_trail_unsupported_scorer() -> None:
    class Plain:
        model_name = "plain"

        def fit(self, batches: object) -> None:
            del batches

        def score_before_observe(self, batch: ModelBatch) -> np.ndarray:
            return np.full(len(batch.events.events), 0.2)

        def observe(self, batch: ModelBatch) -> None:
            del batch

        def reset_state(self) -> None:
            pass

        def save(self, path: Path) -> None:
            del path

    trail = collect_risk_trail(
        Plain(),  # type: ignore[arg-type]
        (_batch(0, 1, "C1", "C2"),),
        (_batch(1, 2, "C2", "C3"),),
        {"ac-a": 0, "ac-b": 1},
    )
    assert trail == {"supported": False, "events": [], "hosts": {}}
