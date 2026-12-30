"""Optimizer/resume checks executed only on the approved cloud worker."""

import sys
import time

import numpy as np
import pytest

from cloud.phase2.identity import ABLATIONS
from cloud.phase2.run_matrix import make_scorer, run
from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.training.cloud_guard import require_cloud
from latmove_tgn.training.hybrid_trainer import TrainingInterrupted, train_temporal_expert

# These checks exercise the genuine training boundary on the approved Linux worker.
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="requires Linux cloud trainer")


@pytest.mark.parametrize("name", ABLATIONS)
def test_cloud_optimizer_resume_matches_uninterrupted(name, tmp_path):
    require_cloud()
    batches = tuple(ModelBatch(EventBatch((AuthEvent(
        index, index, "u", source, destination, "SSH", "Network", True),)),
        np.array([[index / 10., .2]])) for index, (source, destination) in enumerate(
            (("a", "b"), ("b", "c"), ("a", "c"), ("c", "d")), 1))
    hp = {"hidden_dim": 4, "learning_rate": .001}
    full = make_scorer(name, 42, hp, epochs=2)
    train_temporal_expert(full, batches, work_dir=tmp_path / "full", checkpoint_every=1)
    interrupted = make_scorer(name, 42, hp, epochs=2)
    with pytest.raises(TrainingInterrupted):
        train_temporal_expert(interrupted, batches, work_dir=tmp_path / "resume",
                              checkpoint_every=1, interrupt_after_steps=1)
    resumed = make_scorer(name, 42, hp, epochs=2)
    train_temporal_expert(resumed, batches, work_dir=tmp_path / "resume", checkpoint_every=1)
    assert resumed.parameter_fingerprint() == full.parameter_fingerprint()
    assert resumed.ablation_flags == full.ablation_flags


def test_cloud_model_subset_validation(tmp_path, monkeypatch):
    require_cloud()
    monkeypatch.setenv("STAR_TGN_DEADLINE", str(time.time() + 3600))
    for bad in (["not_a_model"], [], ["tgn", "tgn"]):
        with pytest.raises(ValueError):
            run(tmp_path, tmp_path / "out", tmp_path / "cache", models=bad)
