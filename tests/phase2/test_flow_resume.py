import hashlib
import io
import json
import sys

import numpy as np
import pytest

from cloud.phase2.flow_continue import (
    DATASET_HASH,
    audit_results,
    audit_selections,
    cache_audit,
    status_for_returncode,
    work_plan,
)
from cloud.phase2.flow_sync import publish, restore, safe_relative

cloud_trainer = pytest.mark.skipif(sys.platform != "linux", reason="requires Linux cloud trainer")


class ObjectStore:
    def __init__(self):
        self.objects = {}
        self.fail = False

    def upload_fileobj(self, handle, bucket, key):
        if self.fail:
            raise OSError("upload interrupted")
        self.objects[key] = handle.read()

    def download_fileobj(self, bucket, key, handle):
        handle.write(self.objects[key])

    def put_object(self, *, Bucket, Key, Body):
        self.objects[Key] = Body

    def get_object(self, *, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key])}


def test_snapshot_commit_survives_failure_and_restores_exact_bytes(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    checkpoint = source / "training.pt"
    checkpoint.write_bytes(b"old-complete-checkpoint")
    store = ObjectStore()
    known = set()
    first = publish(store, "bucket", "session", {"cache": source}, known)
    checkpoint.write_bytes(b"new-checkpoint")
    store.fail = True
    with pytest.raises(OSError, match="interrupted"):
        publish(store, "bucket", "session", {"cache": source}, known)
    assert json.loads(store.objects["session/latest.json"]) == first
    restore(store, "bucket", "session", tmp_path / "restored")
    assert (tmp_path / "restored/cache/training.pt").read_bytes() == b"old-complete-checkpoint"


def test_snapshot_withholds_mixed_export_marker_and_rejects_blob_corruption(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "scores.parquet").write_bytes(b"scores-v2")
    (run / "complete.json").write_text(json.dumps({"artifact_hashes": {
        "scores.parquet": hashlib.sha256(b"scores-v1").hexdigest()}}))
    store = ObjectStore()
    pointer = publish(store, "bucket", "session", {"results": run})
    manifest = json.loads(store.objects[pointer["manifest_key"]])
    assert manifest["withheld_incomplete_markers"] == ["results/complete.json"]
    assert "results/complete.json" not in manifest["files"]
    store.objects[manifest["files"]["results/scores.parquet"]["key"]] = b"tampered"
    with pytest.raises(ValueError, match="hash/size"):
        restore(store, "bucket", "session", tmp_path / "restored")


def test_flow_resume_orders_cached_core_first_and_classifies_interruption():
    assert work_plan([43, 42])[:2] == [
        (42, "core", ("tgn_attn", "gru")),
        (42, "controls", ("tgn", "xgboost_supervised", "rarity", "isolation_forest"))]
    assert status_for_returncode(75) == "interrupted"
    assert status_for_returncode(1) == "failed"
    assert status_for_returncode(0) == "complete"
    for seeds in ([], [42, 42], [47]):
        with pytest.raises(ValueError):
            work_plan(seeds)


@pytest.mark.parametrize("path", ["../outside", "/absolute", "C:/outside", "a\\b"])
def test_restore_paths_reject_escape_on_linux_and_windows(path):
    with pytest.raises(ValueError, match="unsafe snapshot path"):
        safe_relative(path)


@cloud_trainer
def test_cloud_resume_audits_real_optimizer_signature_and_rejects_wrong_inputs(tmp_path):
    from cloud.star_v3 import run_matrix as runner
    from latmove_tgn.contracts import AuthEvent, EventBatch
    from latmove_tgn.models.base import ModelBatch
    from latmove_tgn.training.cloud_guard import require_cloud

    require_cloud()
    batches = tuple(ModelBatch(EventBatch((AuthEvent(
        i, i, "u", src, dst, "SSH", "Network", True, label=i % 2),)),
        np.array([[i / 10., .2]])) for i, (src, dst) in enumerate(
            (("a", "b"), ("b", "c"), ("a", "c"), ("c", "d")), 1))
    validation = tuple(ModelBatch(EventBatch((AuthEvent(
        i, i, "u", "a", "b", "SSH", "Network", True, label=i % 2),)),
        np.array([[i / 10., .2]])) for i in (10, 11))
    runner.fitted("tgn", 42, runner.GRID[0], batches, validation, tmp_path / "cache", 2)
    data = {"train": batches, "validation": validation}
    audit = cache_audit(runner, data, tmp_path / "cache", epochs=2)
    assert len(audit) == 1 and audit[0]["state"] == "complete"
    expert_path = next((tmp_path / "cache").glob("*/*/expert.pt"))
    expert_path.unlink()
    recovered = cache_audit(runner, data, tmp_path / "cache", epochs=2)
    assert recovered[0]["recovered_missing_expert_export"]
    assert recovered[0]["parameter_fingerprint"] == audit[0]["parameter_fingerprint"]
    with pytest.raises(ValueError, match="unidentified checkpoints"):
        cache_audit(runner, data, tmp_path / "cache", epochs=3)


@cloud_trainer
def test_cloud_exported_hybrid_and_mean_pass_audit_and_reject_tampering(tmp_path):
    import copy

    from cloud.star_v3 import run_matrix as runner
    from latmove_tgn.contracts import AuthEvent, EventBatch
    from latmove_tgn.models.base import ModelBatch
    from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer
    from latmove_tgn.training.cloud_guard import require_cloud

    require_cloud()

    def batch(i):
        features = np.full((1, 33), .2)
        features[0, 32] = i % 2
        return ModelBatch(EventBatch((AuthEvent(
            i, i, "u", "abc"[i % 3], "abc"[(i + 1) % 3], "SSH", "Network",
            True, label=i % 2),)), features)

    data = {"train": tuple(batch(i) for i in range(1, 5)),
            "validation": tuple(batch(i) for i in range(10, 12)),
            "test": tuple(batch(i) for i in range(20, 24))}
    hp = runner.GRID[0]
    graph, _ = runner.fitted("tgn_attn", 42, hp, data["train"], data["validation"],
                              tmp_path / "cache", 2)
    sequence, _ = runner.fitted("gru", 42, hp, data["train"], data["validation"],
                                 tmp_path / "cache", 2)
    gs, ss = runner.collect_expert_scores(graph, sequence, data["train"])
    output = tmp_path / "results"
    names = ["tgn_gru_mean", "star_tgn_hybrid"]
    for name in names:
        model = STARTGNHybridScorer(42, flow_coverage_index=32,
            fusion="average" if name == "tgn_gru_mean" else "learned")
        model.bind_experts(copy.deepcopy(graph), copy.deepcopy(sequence), gs, ss)
        runner.evaluate(model, data, {"dataset_hash": DATASET_HASH},
                        output / "runs" / f"{name}-s42", name, 42, {}, 0.)
    expected = [f"{name}-s42" for name in names]
    assert audit_results(output, expected)["complete_count"] == 2
    (output / "runs/tgn_gru_mean-s42/scores.parquet").write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="artifact hash"):
        audit_results(output, expected)


@pytest.mark.parametrize("name", ["tgn_attn", "gru", "tgn"])
@cloud_trainer
def test_optimizer_resume_matches_uninterrupted_for_flow_experts(name, tmp_path):
    from cloud.star_v3 import run_matrix as runner
    from latmove_tgn.contracts import AuthEvent, EventBatch
    from latmove_tgn.models.base import ModelBatch
    from latmove_tgn.models.star_tgn_hybrid import network_fingerprint
    from latmove_tgn.training.hybrid_trainer import TrainingInterrupted, train_temporal_expert

    batches = tuple(ModelBatch(EventBatch((AuthEvent(
        i, i, "u", source, destination, "SSH", "Network", True),)),
        np.array([[i / 10., .2]])) for i, (source, destination) in enumerate(
            (("a", "b"), ("b", "c"), ("a", "c"), ("c", "d")), 1))
    full = runner.NEURAL[name](42, hidden_dim=4, epochs=2, device="cpu")
    train_temporal_expert(full, batches, work_dir=tmp_path / "full", checkpoint_every=1)
    partial = runner.NEURAL[name](42, hidden_dim=4, epochs=2, device="cpu")
    with pytest.raises(TrainingInterrupted):
        train_temporal_expert(partial, batches, work_dir=tmp_path / "resume",
                              checkpoint_every=1, interrupt_after_steps=1)
    resumed = runner.NEURAL[name](42, hidden_dim=4, epochs=2, device="cpu")
    train_temporal_expert(resumed, batches, work_dir=tmp_path / "resume", checkpoint_every=1)
    assert network_fingerprint(resumed.network) == network_fingerprint(full.network)
    assert resumed.training_losses == full.training_losses


def test_selection_audit_rejects_non_validation_winner(tmp_path):
    grid = [{"hidden_dim": 32}, {"hidden_dim": 64}]
    payload = {"selection_split": "validation", "chosen": grid[0], "trials": [
        {"configuration": grid[0], "validation_ap": .2},
        {"configuration": grid[1], "validation_ap": .1}]}
    path = tmp_path / "gru-selection.json"
    path.write_text(json.dumps(payload))
    assert audit_selections(tmp_path, grid)[0]["chosen"] == grid[0]
    payload["chosen"] = grid[1]
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="validation selection"):
        audit_selections(tmp_path, grid)
