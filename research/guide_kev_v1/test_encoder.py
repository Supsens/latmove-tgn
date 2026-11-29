"""Input contract and optional real-weight CUDA acceptance, synthetic inputs only."""

import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import polars as pl
import pytest


def alert(category, detector):
    return (f"Alert category: {category}\nDetector code: {detector}\nEvidence types: User\n"
            "Evidence rows: 1\nDistinct types: 1\nLinked devices: 0\nLinked accounts: 1")


TOY = [alert("Discovery", 111), alert("Execution", 222)]


def command(source, out):
    return [sys.executable, "-B", "-m", "research.guide_kev_v1.encoder", "--states", str(source), "--out", str(out)]


def test_dense_signatures_keep_exact_state_text(tmp_path):
    from research.guide_kev_v1 import encoder
    source = tmp_path / "states.parquet"
    pl.DataFrame({"signature": [0, 1], "state": TOY}).write_parquet(source)
    assert encoder.read_states(source) == TOY


@pytest.mark.parametrize("frame", [
    {"signature": [0], "state": TOY[:1], "IncidentGrade": ["x"]},
    {"signature": [1, 0], "state": TOY}, {"signature": [0, 2], "state": TOY},
    {"signature": [0.0], "state": TOY[:1]}, {"signature": [0, 1], "state": TOY[:1] * 2},
    {"signature": [0], "state": [None]}, {"signature": [0], "state": [TOY[0] + "\nOrgId: 41"]},
    {"signature": [0], "state": [alert("TruePositive", 111)]},
    {"signature": [0], "state": [TOY[0].replace("Evidence rows: 1", "Evidence rows: -1")]},
])
def test_refuses_ambiguous_index_duplicate_state_and_label_leaks(tmp_path, frame):
    from research.guide_kev_v1 import encoder
    source = tmp_path / "states.parquet"
    pl.DataFrame(frame).write_parquet(source)
    with pytest.raises(ValueError):
        encoder.read_states(source)


def test_existing_outputs_not_overwritten(tmp_path):
    receipt = tmp_path / "encoder.json"
    receipt.write_text("before", encoding="utf8")
    out = subprocess.run(command(tmp_path / "absent.parquet", tmp_path), capture_output=True, text=True)
    assert out.returncode != 0 and "existing" in out.stderr.lower()
    assert receipt.read_text(encoding="utf8") == "before"


def test_chunking_never_combines_token_lengths_and_discards_repeated_tail():
    from research.guide_kev_v1 import encoder
    grouped = list(encoder.equal_length_batches([12, 9, 12, 9, 9], 2))
    assert grouped == [(9, [1, 3], 2), (9, [4, 4], 1), (12, [0, 2], 2)]


@pytest.mark.skipif(os.getenv("GUIDE_KEV_ENCODER_GPU_TEST") != "1", reason="opt in to local pinned BF16 CUDA weights")
def test_two_synthetic_alerts_on_actual_gpu(tmp_path):
    source, out = tmp_path / "toy.parquet", tmp_path / "output"
    pl.DataFrame({"signature": [0, 1], "state": TOY}).write_parquet(source)
    subprocess.run(command(source, out), check=True, timeout=300)
    with np.load(out / "representations.npz", allow_pickle=False) as a:
        assert set(a.files) == {"signature", "embedding", "released", "lanl_tuned"}
        assert a["signature"].tolist() == [0, 1]
        assert a["embedding"].shape == (2, 1024) and a["embedding"].dtype == np.float32
        assert np.isfinite(a["embedding"]).all() and not np.array_equal(*a["embedding"])
        assert not np.array_equal(a["released"], a["lanl_tuned"])
        for key in ("released", "lanl_tuned"):
            assert a[key].shape == (2,) and np.all((a[key] > 0) & (a[key] < 1))
    receipt = json.loads((out / "encoder.json").read_text())
    assert receipt["n_states"] == 2 and receipt["device"].startswith("NVIDIA")
    assert receipt["temperatures"] == {"released": 2.3510958125672174, "lanl_tuned": 1.0}
    assert receipt["parity_max_abs_error"] <= 0.00001
    assert receipt["batch_geometry_check"]["per_head_abs_error_limit"] == 0.015
    assert receipt["batch_geometry_check"]["embedding_cosine_minimum"] == 0.999
