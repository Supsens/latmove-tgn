"""Local inference-only parity check against a hash-verified research checkpoint."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from latmove_tgn.contracts import EventBatch
from latmove_tgn.models.base import ModelBatch
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.streaming.engine import InferenceEvent


def check(checkpoint: Path, marker: Path):
    expected = json.loads(marker.read_text())["artifact_hashes"]["checkpoint/model.pt"]
    actual = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("downloaded checkpoint hash does not match completed run")
    first, second = TGNScorer.load(checkpoint), TGNScorer.load(checkpoint)
    for model in (first, second):
        model.reset_state()
        model.node_to_index.clear()
        for parameter in model.network.parameters():
            parameter.requires_grad_(False)
    fingerprint = first.parameter_fingerprint()
    values, latencies = [], []
    for identity, at in enumerate((1., 2., 2.5, 4.), 1):
        batch = ModelBatch(EventBatch((InferenceEvent(
            identity, at, "fixture-user", "fixture-a", "fixture-b", "SSH", "Network", True),)),
            np.linspace(-.5, .5, first.feature_dim).reshape(1, -1))
        start = time.perf_counter()
        a = first.score_before_observe(batch)
        latencies.append((time.perf_counter() - start) * 1000)
        b = second.score_before_observe(batch)
        np.testing.assert_array_equal(a, b)
        first.observe(batch)
        second.observe(batch)
        values.extend(a.tolist())
    assert first.memory_snapshot() == second.memory_snapshot()
    assert first.parameter_fingerprint() == fingerprint == second.parameter_fingerprint()
    return {"checkpoint_sha256": actual, "parameter_fingerprint": fingerprint,
            "parity": "exact across two fresh-state loads", "fixture_scores": values,
            "score_latency_ms": latencies, "weights_unchanged": True,
            "scope": ("real trained checkpoint; artificial fixed feature vectors; "
                      "no transfer/efficacy claim")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("marker", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = check(args.checkpoint, args.marker)
    args.output.write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))
