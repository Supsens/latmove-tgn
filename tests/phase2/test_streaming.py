import json
from dataclasses import replace

import numpy as np
import pytest
from pydantic import ValidationError

from latmove_tgn.api.live_schemas import LiveEvent
from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import InferenceEvent, IngestError, StreamEngine


def engine_at(tmp_path, bundle_dir, **kwargs):
    return StreamEngine(tmp_path / "stream.sqlite", InferenceBundle(bundle_dir), "lab",
                        clock=lambda: 1000, lateness_seconds=0, **kwargs)


def test_score_before_observe_matches_direct_frozen_model(tmp_path, bundle_dir, event_factory):
    direct = InferenceBundle(bundle_dir)
    fingerprint = direct.model.parameter_fingerprint()
    engine = engine_at(tmp_path, bundle_dir)
    try:
        expected = []
        for index, timestamp in enumerate((990_000_000, 990_500_000, 992_000_000), 1):
            event = event_factory(str(index), timestamp)
            engine.ingest(event)
            engine.process_ready()
            batch = EventBatch((InferenceEvent(index, timestamp / 1e6, "user-a", "host-a", "host-b",
                                                "SSH", "RemoteInteractive", True),))
            mb = ModelBatch(batch, (direct.features.transform(batch) - direct.mean) / direct.std)
            expected.extend(direct.model.score_before_observe(mb))
            direct.model.observe(mb)
            direct.features.observe(batch)
        np.testing.assert_array_equal(expected, [r["anomaly_score"] for r in engine.decisions()])
        assert engine.bundle.features.snapshot() == direct.features.snapshot()
        assert engine.bundle.model.parameter_fingerprint() == fingerprint
        assert engine.decisions()[1]["event_time_us"] == 990_500_000
    finally:
        engine.close()


@pytest.mark.parametrize("stage", ["after_score", "after_observe", "before_commit", "after_commit"])
def test_crash_boundary_recovers_one_logical_update(tmp_path, bundle_dir, event_factory, stage):
    engine = engine_at(tmp_path, bundle_dir)
    records = [event_factory("a"), event_factory("b", destination_host="host-c")]
    for event in records:
        engine.ingest(event)
    epoch = engine.epoch

    def crash(point):
        if point == stage:
            raise RuntimeError("injected crash")

    engine._fault = crash
    with pytest.raises(RuntimeError, match="injected"):
        engine.process_ready()
    engine.close()
    recovered = engine_at(tmp_path, bundle_dir)
    try:
        recovered.process_ready()
        assert recovered.epoch == epoch
        assert len(recovered.decisions()) == 2
        assert recovered.bundle.features.total_events == 2
        assert len(recovered.bundle.model.observed_event_ids) == 2
        for event in records:
            assert recovered.ingest(event)["duplicate"]
        assert recovered.process_ready() == 0
        assert recovered.bundle.features.total_events == 2
    finally:
        recovered.close()


def test_equal_time_arrival_order_and_lateness(tmp_path, bundle_dir, event_factory):
    states = []
    scores = []
    for index, order in enumerate((("a", "b"), ("b", "a"))):
        now = [1000.]
        engine = StreamEngine(tmp_path / f"{index}.sqlite", InferenceBundle(bundle_dir), "lab",
                              clock=lambda now=now: now[0])
        try:
            for identity in order:
                engine.ingest(event_factory(identity, destination_host=f"host-{identity}"))
            assert engine.process_ready() == 0
            now[0] += 2.1
            assert engine.process_ready() == 2
            states.append(engine.bundle.model.memory_snapshot()[:3])
            scores.append([r["anomaly_score"] for r in engine.decisions()])
            late = engine.ingest(event_factory("late"))
            assert late["status"] == "quarantined"
            assert engine.bundle.features.total_events == 2
        finally:
            engine.close()
    assert states[0] == states[1]
    assert scores[0] == scores[1]


def test_event_watermark_processes_past_before_future(tmp_path, bundle_dir, event_factory):
    engine = StreamEngine(tmp_path / "stream.sqlite", InferenceBundle(bundle_dir), "lab",
                          clock=lambda: 1000)
    try:
        engine.ingest(event_factory("future", 996_000_000))
        engine.ingest(event_factory("past", 990_000_000))
        assert engine.process_ready() == 1
        assert engine.decisions()[0]["event_time_us"] == 990_000_000
        assert engine.bundle.features.total_events == 1
    finally:
        engine.close()


def test_duplicate_conflict_missing_fields_and_capacity(tmp_path, bundle_dir, event_factory):
    engine = engine_at(tmp_path, bundle_dir, max_events=3)
    try:
        event = event_factory(authentication_type="new-auth", user=None)
        engine.ingest(event)
        assert engine.ingest(event)["duplicate"]
        with pytest.raises(IngestError) as conflict:
            engine.ingest(event.model_copy(update={"user": "different"}))
        assert conflict.value.status == 409
        engine.process_ready()
        decision = engine.decisions()[0]
        assert decision["missing_fields"] == ["user"]
        assert decision["unknown_categories"] == ["authentication_type"]
        unknown = engine.ingest(event_factory("unknown", 991_000_000, outcome="unknown"))
        assert unknown["status"] == "unscored"
        engine.ingest(event_factory("second", 992_000_000))
        with pytest.raises(IngestError, match="capacity"):
            engine.ingest(event_factory("overflow", 993_000_000))
        engine.process_ready()
        assert engine.bundle.features.total_events == 2
    finally:
        engine.close()


def test_environment_and_exclusive_owner(tmp_path, bundle_dir, event_factory):
    engine = engine_at(tmp_path, bundle_dir)
    with pytest.raises(RuntimeError, match=r"owner|state-owning"):
        engine_at(tmp_path, bundle_dir)
    with pytest.raises(IngestError) as error:
        engine.ingest(event_factory(environment_id="other"))
    assert error.value.status == 403
    engine.close()
    with pytest.raises(ValueError, match="mismatch"):
        StreamEngine(tmp_path / "stream.sqlite", InferenceBundle(bundle_dir), "other",
                     lateness_seconds=0)


def test_bundle_hash_schema_and_flags_rejected(bundle_dir):
    path = bundle_dir / "bundle.json"
    manifest = json.loads(path.read_text())
    manifest["model_name"] = "tgn_no_time"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="flags"):
        InferenceBundle(bundle_dir)
    manifest["model_name"] = "tgn"
    manifest["feature_names"].append("feature_flow_matched_1800s")
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="feature"):
        InferenceBundle(bundle_dir)


def test_labels_scores_and_unresolved_hosts_are_rejected(event_factory):
    payload = event_factory().model_dump()
    forbidden = ({"label": 0}, {"anomaly_score": .99},
                 {"scenario_id": "attack"}, {"source_host": "-"})
    for extra in forbidden:
        with pytest.raises(ValidationError):
            LiveEvent.model_validate({**payload, **extra})
    event = InferenceEvent(1, 1., "", "a", "b", "", "", True)
    assert not hasattr(event, "label")
    assert replace(event, timestamp=1.5).timestamp == 1.5


def test_evidence_uses_strict_past_alerts_and_bundle_tampering_fails(
        tmp_path, bundle_dir, event_factory):
    path = bundle_dir / "bundle.json"
    manifest = json.loads(path.read_text())
    manifest["threshold"] = 0
    path.write_text(json.dumps(manifest))
    engine = engine_at(tmp_path, bundle_dir)
    try:
        engine.ingest(event_factory("a", source_host="host-a", destination_host="host-b"))
        engine.ingest(event_factory("b", source_host="host-b", destination_host="host-c"))
        engine.process_ready()
        assert [d["evidence_event_ids"] for d in engine.decisions()] == [[1], [2]]
        engine.ingest(event_factory("c", 991_000_000,
                                    source_host="host-c", destination_host="host-d"))
        engine.process_ready()
        assert engine.decisions()[-1]["evidence_event_ids"] == [2, 3]
    finally:
        engine.close()
    with (bundle_dir / "model.pt").open("ab") as weights:
        weights.write(b"tampered")
    with pytest.raises(ValueError, match="hash mismatch"):
        InferenceBundle(bundle_dir)
