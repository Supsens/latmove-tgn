import hashlib
import json

import numpy as np
import pytest
import torch

from cloud.phase2.identity import ABLATIONS, expert_identity, source_identity
from cloud.phase2.run_matrix import make_scorer, verify_complete
from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.tgn import TGNScorer, _TGNNetwork


def test_mechanism_flags_survive_checkpoints_and_change_execution(tmp_path):
    identities = set()
    logits = []
    for name, flags in ABLATIONS.items():
        scorer = make_scorer(name, 42, {"hidden_dim": 4, "learning_rate": .001})
        scorer.feature_dim = 2
        scorer.network = _TGNNetwork(2, 4)
        with torch.no_grad():
            for parameter in scorer.network.parameters():
                parameter.fill_(.05)
        def batch(at):
            return ModelBatch(EventBatch((AuthEvent(at, at, "u", "a", "b", "SSH", "x", True),)),
                              np.array([[.2, .4]]))
        scorer.observe(batch(1))
        if name == "tgn_no_memory":
            assert not scorer.memory
        path = tmp_path / f"{name}.pt"
        scorer.save(path)
        loaded = TGNScorer.load(path)
        assert loaded.ablation_flags == scorer.ablation_flags
        for flag, value in flags.items():
            assert getattr(loaded, flag) == value
        np.testing.assert_array_equal(
            scorer.score_before_observe(batch(3)), loaded.score_before_observe(batch(3)))
        logits.append(float(loaded.score_before_observe(batch(3))[0]))
        identities.add(expert_identity("source-a", "dataset", name, 42, {}, 20))
    assert len(identities) == 4
    assert len(set(logits)) == 4
    assert expert_identity("source-b", "dataset", "tgn", 42, {}, 20) not in identities


def test_source_identity_includes_uncommitted_adapter(tmp_path):
    source = tmp_path / "src/latmove_tgn"
    source.mkdir(parents=True)
    file = source / "adapter.py"
    file.write_text("VERSION = 1")
    first = source_identity(tmp_path)
    file.write_text("VERSION = 2")
    second = source_identity(tmp_path)
    assert first["sha256"] != second["sha256"]
    actual = hashlib.sha256(file.read_bytes()).hexdigest()
    assert second["files"]["src/latmove_tgn/adapter.py"] == actual


def test_completed_run_corruption_is_not_silently_resumed(tmp_path):
    artifact = tmp_path / "scores.parquet"
    artifact.write_bytes(b"frozen-evidence")
    (tmp_path / "complete.json").write_text(json.dumps({"artifact_hashes": {
        "scores.parquet": hashlib.sha256(artifact.read_bytes()).hexdigest()}}))
    verify_complete(tmp_path)
    artifact.write_bytes(b"changed-evidence")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_complete(tmp_path)
