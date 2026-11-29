"""Cloud-only reconstruction parity against saved, training-partition features."""

import hashlib
import time
from pathlib import Path

import numpy as np
import polars as pl

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import InferenceEvent
from latmove_tgn.training.cloud_guard import require_cloud


def verify_training_parity(bundle_path: Path, dataset: Path, *, already_scaled: bool) -> dict:
    require_cloud()
    bundle = InferenceBundle(bundle_path)
    reference = TGNScorer.load(bundle_path / "model.pt")
    reference.reset_state()
    reference.node_to_index.clear()
    event_columns = ["event_id", "timestamp", "source_user", "source_host", "destination_host",
                     "authentication_type", "logon_type", "success"]
    feature_columns = ["feature_" + name for name in bundle.manifest.feature_names]
    path = dataset / "train.parquet"
    frame = pl.read_parquet(path, columns=event_columns + feature_columns)
    if not frame.height or not frame["timestamp"].is_sorted():
        raise ValueError("training rows must be non-empty and chronological")
    maximum_feature_error = maximum_score_error = 0.
    started = time.perf_counter()
    groups = 0
    for group in frame.partition_by("timestamp", maintain_order=True):
        events = tuple(InferenceEvent(**row) for row in group.select(event_columns).to_dicts())
        batch = EventBatch(events)
        actual = (bundle.features.transform(batch) - bundle.mean) / bundle.std
        expected = group.select(feature_columns).to_numpy()
        if not already_scaled:
            expected = (expected - bundle.mean) / bundle.std
        maximum_feature_error = max(maximum_feature_error, float(np.abs(actual - expected).max()))
        np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10,
                                   err_msg="operational features differ from saved training features")
        actual_batch, expected_batch = ModelBatch(batch, actual), ModelBatch(batch, expected)
        a = bundle.model.score_before_observe(actual_batch)
        b = reference.score_before_observe(expected_batch)
        maximum_score_error = max(maximum_score_error, float(np.abs(a - b).max()))
        # Float32 kernels/layouts can differ by an ULP even with equal input values.
        # Check the full stream at a declared float32 tolerance and record the
        # measured maximum instead of claiming bit-identical score execution.
        bundle.model.observe(actual_batch)
        reference.observe(expected_batch)
        bundle.features.observe(batch)
        groups += 1
    if bundle.model.parameter_fingerprint() != reference.parameter_fingerprint():
        raise ValueError("frozen weight fingerprint changed")
    if maximum_score_error > 1e-6:
        raise ValueError(f"score reconstruction exceeded float32 tolerance: {maximum_score_error}")
    return {"status": "passed", "partition": "train", "events": frame.height, "groups": groups,
            "feature_max_absolute_error": maximum_feature_error,
            "score_max_absolute_error": maximum_score_error,
            "score_absolute_tolerance": 1e-6,
            "training_parquet_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bundle_hash": bundle.bundle_hash, "seconds": time.perf_counter() - started,
            "labels_read": False, "weights_updated": False,
            "scope": "serving feature/score reconstruction, not held-out detection evaluation"}
