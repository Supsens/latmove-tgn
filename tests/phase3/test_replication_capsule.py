import csv
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_retro_rank_keeps_best_route_rep_and_breaks_score_ties_by_candidate_id():
    script = ROOT / "packaging/phase3-capsule/replicate.py"
    if not script.is_file():
        pytest.fail("Portable replication runner is not implemented")
    spec = importlib.util.spec_from_file_location("phase3_replica", script)
    replica = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(replica)
    reviews = replica.review([.7, .8, .8, .9, .5], [b"b", b"c", b"a", b"z", b"f"],
                             [b"x", b"x", b"y", b"z", b"x"], [0, 0, 0, 0, 28800],
                             [0, 28800, 57600], budget=2)
    assert reviews == [(3, 0, 1), (2, 0, 2), (4, 28800, 1)]


def test_capsule_refits_in_extracted_folder_and_rejects_changed_heldout_labels(tmp_path):
    builder = ROOT / "scripts/phase3_replication_capsule.py"
    if not builder.is_file():
        pytest.fail("Portable replication builder is not implemented")
    zip_target = tmp_path / "capsule.zip"
    result = subprocess.run([sys.executable, "-B", "-m", "scripts.phase3_replication_capsule",
                             "--out", str(zip_target)], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    folder = tmp_path / "outside-checkout"
    with zipfile.ZipFile(zip_target) as archive:
        assert set(archive.namelist()) == {
            "README.md", "replicate.py", "requirements.txt", "config.json", "manifest.json",
            "development.npz", "holdout.npz", "holdout_refs.csv", "expected/comparison.csv",
            "expected/family_counts.csv", "expected/verification.json",
        }
        archive.extractall(folder)
    command = [sys.executable, "-I", "-B", "replicate.py", "--out", "verified"]
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    with (folder / "verified/comparison.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [(r["candidate_ap"], r["exact_prefix_hits"], r["reviewed"]) for r in rows] == [
        ("0.28312691", "0", "5"), ("0.41471393", "4", "5")]
    receipt = json.loads((folder / "verified/verification.json").read_bytes())
    assert len(receipt["prediction_and_queue_before_target_join_sha256"]) == 64
    with (folder / "holdout_refs.csv").open("ab") as stream:
        stream.write(b"\n")
    broken = subprocess.run(command[:-1] + ["tampered"], cwd=folder, capture_output=True, text=True)
    assert broken.returncode != 0
    assert "Input digest mismatch: holdout_refs.csv" in broken.stderr
    assert not (folder / "tampered").exists()
