import json
import os
from zipfile import ZipFile, ZipInfo

import pytest

from cloud.phase2.flow_continue import work_plan
from runtime.portable import artifacts
from runtime.portable.session import provider


def test_archive_restore_preserves_checkpoint_and_rejects_wrong_identity(tmp_path):
    state = tmp_path / "state"
    (state / "cache").mkdir(parents=True)
    (state / "cache/training.pt").write_bytes(b"atomic optimizer fixture")
    store = tmp_path / "store"
    identity = {"source": "pinned-source", "dataset": "unchanged-data"}
    artifacts.snapshot(state, store, identity)
    artifacts.restore(store / "latest.json", tmp_path / "restored", identity)
    assert (tmp_path / "restored/cache/training.pt").read_bytes() == b"atomic optimizer fixture"
    with pytest.raises(ValueError, match="identity"):
        artifacts.restore(store / "latest.json", tmp_path / "wrong", {"source": "changed"})


def test_failed_snapshot_publication_keeps_previous_pointer(tmp_path, monkeypatch):
    state = tmp_path / "state"
    (state / "cache").mkdir(parents=True)
    checkpoint = state / "cache/training.pt"
    checkpoint.write_bytes(b"old-checkpoint")
    store = tmp_path / "store"
    old = artifacts.snapshot(state, store, {"source": "test"})
    checkpoint.write_bytes(b"new-checkpoint")

    def interrupted(*args, **kwargs):
        raise OSError("interrupted transfer")

    monkeypatch.setattr(artifacts.shutil, "copyfile", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        artifacts.snapshot(state, store, {"source": "test"})
    assert json.loads((store / "latest.json").read_text()) == old


def test_snapshot_withholds_inconsistent_completion_marker(tmp_path):
    state = tmp_path / "state"
    run = state / "evidence/results/model"
    run.mkdir(parents=True)
    (run / "scores.parquet").write_bytes(b"new-scores")
    (run / "complete.json").write_text(json.dumps({"artifact_hashes": {
        "scores.parquet": "outdated-hash"}}))
    store = tmp_path / "store"
    artifacts.snapshot(state, store, {})
    artifacts.restore(store / "latest.json", tmp_path / "restored", {})
    assert not (tmp_path / "restored/evidence/results/model/complete.json").exists()
    assert (tmp_path / "restored/evidence/results/model/scores.parquet").exists()


@pytest.mark.parametrize("name", ["../outside", "/absolute", "C:/outside", "a\\b"])
def test_archive_extraction_rejects_escape(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as output:
        info = ZipInfo(name)
        # Write the literal generic fixture name; Windows otherwise normalizes
        # a benign separator variant into a *different*, already canonical name.
        info.filename = name
        output.writestr(info, "not extracted")
    with pytest.raises(ValueError, match="unsafe"):
        artifacts.extract_checked(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_snapshot_tampering_never_publishes_restore_directory(tmp_path):
    state = tmp_path / "state"
    (state / "cache").mkdir(parents=True)
    (state / "cache/training.pt").write_bytes(b"original")
    store = tmp_path / "store"
    pointer = artifacts.snapshot(state, store, {})
    (store / pointer["file"]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="SHA-256"):
        artifacts.restore(store / "latest.json", tmp_path / "restored", {})
    assert not (tmp_path / "restored").exists()


def test_core_only_plan_does_not_start_baseline_search():
    assert work_plan([42], ("core",)) == [(42, "core", ("tgn_attn", "gru"))]
    with pytest.raises(ValueError, match="stages"):
        work_plan([42], ("core", "core"))


def test_windows_cannot_be_mislabelled_as_a_hosted_runtime(monkeypatch):
    monkeypatch.setattr("runtime.portable.session.platform.system", lambda: "Windows")
    monkeypatch.setenv("KAGGLE_KERNEL_RUN_TYPE", "Interactive")
    with pytest.raises(RuntimeError, match="hosted"):
        provider()


def test_snapshot_retention_keeps_two_recoverable_generations(tmp_path):
    state = tmp_path / "state"
    (state / "cache").mkdir(parents=True)
    store = tmp_path / "store"
    pointers = []
    for generation in range(3):
        (state / "cache/training.pt").write_bytes(bytes([generation]))
        pointers.append(artifacts.snapshot(state, store, {}))
        artifacts.prune_snapshots(store, {})
    assert not (store / pointers[0]["file"]).exists()
    for index, pointer in enumerate(pointers[1:], 1):
        destination = tmp_path / f"restored-{index}"
        artifacts.restore(store / (pointer["file"] + ".json"), destination, {})
        assert (destination / "cache/training.pt").read_bytes() == bytes([index])
    with pytest.raises(ValueError, match="another input"):
        artifacts.snapshot(state, store, {"changed": True})


def test_bounded_child_stops_and_keeps_its_log(tmp_path):
    import os
    import sys

    from runtime.portable.session import command

    log = tmp_path / "child.log"
    code = command([sys.executable, "-c", "import time; print('started', flush=True); time.sleep(60)"],
                   log, tmp_path, os.environ.copy(), timeout=.1)
    assert code == 124
    assert "started" in log.read_text()


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="hosted supervisor uses POSIX process groups")
def test_outer_timeout_kills_entire_process_group(monkeypatch):
    import signal
    import subprocess

    from runtime.portable import supervisor

    calls = []

    class Process:
        pid = 12345

        def wait(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired("session", timeout)
            return -9

    monkeypatch.setattr(supervisor, "provider", lambda: "kaggle")
    monkeypatch.setattr(supervisor.subprocess, "Popen", lambda *a, **k: Process())
    monkeypatch.setattr(supervisor.os, "killpg", lambda *args: calls.append(args))
    monkeypatch.setattr(supervisor.time, "sleep", lambda seconds: None)
    assert supervisor.supervise([], 30) == 124
    assert calls == [(12345, signal.SIGTERM), (12345, signal.SIGKILL)]
