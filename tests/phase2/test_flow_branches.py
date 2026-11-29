"""Integrity boundaries for merging independently preserved flow snapshots."""

import json

import pytest

from runtime.portable.artifacts import restore, snapshot

try:
    # Hosted notebooks place the explicitly hashed helper beside this test.
    from merge_flow import merge
except ModuleNotFoundError:
    from runtime.portable.merge_flow import merge


def branch(root, name, files, identity):
    state = root / name
    for relative, content in files.items():
        target = state / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    store = root / (name + "-output")
    snapshot(state, store, identity)
    return store / "latest.json"


def test_static_branch_cannot_replace_primary_cache_or_neural_results(tmp_path):
    identity = {"input_sha256": "approved"}
    primary = branch(tmp_path, "core", {
        "cache/tgn/training.pt": b"new optimizer",
        "evidence/results/lanl-flow/protocol.json": b"same protocol",
        "evidence/results/lanl-flow/runs/gru-s42/manifest.json": b"new neural result",
    }, identity)
    static = branch(tmp_path, "static", {
        "cache/tgn/training.pt": b"stale optimizer",
        "evidence/results/lanl-flow/protocol.json": b"same protocol",
        "evidence/results/lanl-flow/runs/gru-s42/manifest.json": b"stale neural result",
        "evidence/results/lanl-flow/runs/rarity-s42/manifest.json": b"static result",
    }, identity)
    state, store = tmp_path / "merged", tmp_path / "merged-output"
    merge(primary, [static], state, store, "approved")
    restored = tmp_path / "fresh-session"
    restore(store / "latest.json", restored, identity)
    assert (restored / "cache/tgn/training.pt").read_bytes() == b"new optimizer"
    assert (restored / "evidence/results/lanl-flow/runs/gru-s42/manifest.json").read_bytes() == b"new neural result"
    assert (restored / "evidence/results/lanl-flow/runs/rarity-s42/manifest.json").read_bytes() == b"static result"


def test_conflicting_static_result_does_not_publish_a_snapshot(tmp_path):
    identity = {"input_sha256": "approved"}
    relative = "evidence/results/lanl-flow/runs/rarity-s42/manifest.json"
    primary = branch(tmp_path, "core", {relative: b"original"}, identity)
    static = branch(tmp_path, "static", {relative: b"different"}, identity)
    store = tmp_path / "merged-output"
    with pytest.raises(ValueError, match="conflicting"):
        merge(primary, [static], tmp_path / "merged", store, "approved")
    assert not (store / "latest.json").exists()


def test_different_input_identity_is_rejected_before_restore(tmp_path):
    primary = branch(tmp_path, "core", {}, {"input_sha256": "approved"})
    static = branch(tmp_path, "static", {}, {"input_sha256": "other"})
    state = tmp_path / "merged"
    with pytest.raises(ValueError, match="identities differ"):
        merge(primary, [static], state, tmp_path / "merged-output", "approved")
    assert not state.exists()


def test_corrupted_branch_is_rejected_before_merge(tmp_path):
    identity = {"input_sha256": "approved"}
    primary = branch(tmp_path, "core", {}, identity)
    static = branch(tmp_path, "static", {}, identity)
    pointer = json.loads(static.read_text())
    (static.parent / pointer["file"]).write_bytes(b"incomplete transfer")
    store = tmp_path / "merged-output"
    with pytest.raises(ValueError, match="SHA-256"):
        merge(primary, [static], tmp_path / "merged", store, "approved")
    assert not (store / "latest.json").exists()
