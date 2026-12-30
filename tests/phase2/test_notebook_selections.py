"""Hosted standalone generator checks with synthetic ZIPs and a controller sentinel.

Package with prepare_portable_checks.py --suite selections; no research imports
or repository conftest are needed.
"""

import hashlib
import importlib.util
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest


spec = importlib.util.spec_from_file_location(
    "standalone_notebook_generator",
    Path(__file__).resolve().parents[2] / "scripts/prepare_portable_notebook.py",
)
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)

MODELS = ("tgn_attn", "gru", "hybrid")
PREFIX = "evidence/results/lanl-flow/"


def selection_bytes(model):
    return json.dumps({
        "selection_split": "validation",
        "chosen": {"hidden_dim": 32, "learning_rate": .003 if model == "tgn_attn" else .001},
        "trials": [],
    }, indent=2).encode("utf-8")


def audit_records():
    return [{"model": model, "sha256": hashlib.sha256(selection_bytes(model)).hexdigest(),
             "chosen": json.loads(selection_bytes(model))["chosen"]} for model in MODELS]


def write_audit(root, records=None):
    path = root / "selection-audit.json"
    path.write_text(json.dumps(audit_records() if records is None else records), encoding="utf-8")
    return path


def release(root):
    path = root / "release"
    (path / "kaggle").mkdir(parents=True)
    notebook = {"cells": [
        {"cell_type": "code", "id": "settings", "source": [
            "from pathlib import Path\n",
            "import hashlib, json, zipfile\n",
            "JOB = 'verify'\n",
            "SEEDS = '42'\n",
            "MINUTES = 90\n",
            "RESUME_POINTER = None\n",
        ]},
        {"cell_type": "code", "id": "run", "source": ["controller_started = True\n"]},
    ]}
    (path / "kaggle/kaggle_flow_resume.ipynb").write_text(json.dumps(notebook), encoding="utf-8")
    (path / "kaggle/kernel-metadata.json").write_text(json.dumps({"dataset_sources": []}),
                                                     encoding="utf-8")
    return path


def task(root, *, job="core", seeds="43", records=None, frozen=True,
         resume_kernel=None, branch_dataset=None, branch_package=None):
    output = root / "task"
    generator.prepare(release(root), output, "supsen/standalone-selection-check", job, seeds, 90,
                      resume_kernel=resume_kernel, branch_dataset=branch_dataset,
                      branch_package=branch_package,
                      frozen_selections=write_audit(root, records) if frozen else None)
    return json.loads((output / "kaggle_flow_resume.ipynb").read_text(encoding="utf-8"))


def snapshot(root, *, files=None, prefix="", filename="core.bin"):
    path = root / filename
    if files is None:
        files = {model: selection_bytes(model) for model in MODELS}
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for model, content in files.items():
            archive.writestr(prefix + PREFIX + model + "-selection.json", content)
        # A guard must only read selection JSON, never deserialize any weights.
        archive.writestr(prefix + "cache/expert.pt", b"invalid weight bytes; do not deserialize")
    pointer = root / (filename + ".json")
    pointer.write_text(json.dumps({"file": filename, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                   "identity": {"input_sha256": "synthetic"}}), encoding="utf-8")
    return path, pointer


def settings(notebook):
    namespace = {}
    exec("".join(notebook["cells"][0]["source"]), namespace)
    return namespace


def run(notebook, namespace):
    exec("".join(notebook["cells"][1]["source"]), namespace)


@pytest.mark.parametrize("seeds", ["43", "44", "45", "46", "42,43", "43,44,45,46"])
def test_later_core_seeds_require_frozen_audit_before_packaging(tmp_path, seeds):
    with pytest.raises(ValueError, match="require --frozen-selections"):
        task(tmp_path, seeds=seeds, frozen=False)
    assert not (tmp_path / "task").exists()


@pytest.mark.parametrize("job,seeds", [("core", "42"), ("controls", "43"), ("verify", "43")])
def test_existing_unpinned_invocations_remain_usable(tmp_path, job, seeds):
    notebook = task(tmp_path, job=job, seeds=seeds, frozen=False)
    namespace = settings(notebook)
    run(notebook, namespace)
    assert namespace["controller_started"] is True
    assert "FROZEN_SELECTIONS" not in namespace


@pytest.mark.parametrize("job,seeds", [("core", "43"), ("core", "42"), ("controls", "42")])
def test_unchanged_pinned_snapshot_reaches_controller(tmp_path, job, seeds):
    notebook = task(tmp_path, job=job, seeds=seeds)
    namespace = settings(notebook)
    expected = {row["model"]: {"sha256": row["sha256"], "chosen": row["chosen"]}
                for row in audit_records()}
    assert namespace["FROZEN_SELECTIONS"] == expected
    _, namespace["RESUME_POINTER"] = snapshot(tmp_path)
    run(notebook, namespace)
    assert namespace["controller_started"] is True


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("change", ["missing", "bytes", "chosen"])
def test_missing_or_changed_selection_blocks_controller_even_with_valid_snapshot_hash(tmp_path, model, change):
    notebook = task(tmp_path)
    namespace = settings(notebook)
    files = {name: selection_bytes(name) for name in MODELS}
    if change == "missing":
        del files[model]
    elif change == "bytes":
        files[model] += b"\n"  # Chosen is unchanged, but the audited bytes differ.
    else:
        payload = json.loads(files[model])
        payload["chosen"]["hidden_dim"] = 64
        files[model] = json.dumps(payload).encode("utf-8")
    _, namespace["RESUME_POINTER"] = snapshot(tmp_path, files=files)
    with pytest.raises(ValueError, match="Frozen selection (missing or duplicate|SHA-256 mismatch)"):
        run(notebook, namespace)
    assert "controller_started" not in namespace


def test_chosen_pin_mismatch_is_rejected_even_when_bytes_hash_matches(tmp_path):
    records = audit_records()
    records[0]["chosen"]["hidden_dim"] = 64
    notebook = task(tmp_path, records=records)
    namespace = settings(notebook)
    _, namespace["RESUME_POINTER"] = snapshot(tmp_path)
    with pytest.raises(ValueError, match="chosen configuration mismatch: tgn_attn"):
        run(notebook, namespace)
    assert "controller_started" not in namespace


def test_changed_snapshot_hash_blocks_controller(tmp_path):
    notebook = task(tmp_path)
    namespace = settings(notebook)
    path, namespace["RESUME_POINTER"] = snapshot(tmp_path)
    with path.open("ab") as handle:
        handle.write(b"changed archive")
    with pytest.raises(ValueError, match="snapshot SHA-256 mismatch"):
        run(notebook, namespace)
    assert "controller_started" not in namespace


@pytest.mark.parametrize("missing", [False, True])
def test_pins_also_check_initial_input_when_no_resume_pointer(tmp_path, missing):
    notebook = task(tmp_path, seeds="42")
    namespace = settings(notebook)
    files = {name: selection_bytes(name) for name in MODELS}
    if missing:
        del files["hybrid"]
    namespace["INPUT"], _ = snapshot(tmp_path, files=files, prefix="initial-state/")
    if missing:
        with pytest.raises(ValueError, match="missing or duplicate: hybrid"):
            run(notebook, namespace)
        assert "controller_started" not in namespace
    else:
        run(notebook, namespace)
        assert namespace["controller_started"] is True


@pytest.mark.parametrize("problem", ["not-list", "not-record", "missing-field", "missing-model",
                                     "extra-model", "duplicate", "bad-sha256", "bad-chosen", "overflow"])
def test_malformed_or_duplicate_audit_is_rejected_without_output(tmp_path, problem):
    records = audit_records()
    if problem == "not-list":
        records = {"records": records}
    elif problem == "not-record":
        records[0] = "tgn_attn"
    elif problem == "missing-field":
        del records[0]["chosen"]
    elif problem == "missing-model":
        records.pop()
    elif problem == "extra-model":
        records.append({**records[0], "model": "tgn"})
    elif problem == "duplicate":
        records.append(records[0].copy())
    elif problem == "bad-sha256":
        records[0]["sha256"] = "not-a-sha256"
    elif problem == "overflow":
        records[0]["chosen"]["learning_rate"] = float("inf")
    else:
        records[0]["chosen"] = []
    with pytest.raises(ValueError):
        task(tmp_path, records=records)
    assert not (tmp_path / "task").exists()


@pytest.mark.parametrize("content", ['[{"model":"gru","model":"hybrid"}]',
                                   '[{"chosen":{"learning_rate":NaN}}]', '{broken json'])
def test_duplicate_json_keys_and_non_json_values_are_rejected(tmp_path, content):
    audit = tmp_path / "bad-audit.json"
    audit.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        generator.prepare(release(tmp_path), tmp_path / "task", "supsen/standalone-selection-check",
                          "core", "43", 90, frozen_selections=audit)
    assert not (tmp_path / "task").exists()


def test_branch_dataset_checks_core_selection_not_static_selection(tmp_path, monkeypatch):
    input_root = tmp_path / "input"
    input_root.mkdir()
    working = tmp_path / "working"
    working.mkdir()
    branch_files = {}
    for name in ("core", "static"):
        files = {model: selection_bytes(model) for model in MODELS}
        if name == "core":
            del files["hybrid"]
        path, pointer = snapshot(input_root, files=files, filename=name + ".bin")
        payload = json.loads(pointer.read_text(encoding="utf-8"))
        branch_files[name] = {"pointer": pointer.name, "snapshot": path.name, "sha256": payload["sha256"]}
    manifest = {"format": "portable-flow-branches-v1", "dataset_id": "supsen/synthetic-branches",
                "dataset_version": 3, **branch_files}
    (input_root / "branch-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    notebook = task(tmp_path, branch_dataset="supsen/synthetic-branches/3", branch_package=input_root)
    original_rglob = Path.rglob
    original_write_text = Path.write_text

    def mapped_rglob(path, pattern):
        return original_rglob(input_root if path.as_posix() == "/kaggle/input" else path, pattern)

    def mapped_write_text(path, content, *args, **kwargs):
        if path.as_posix() == "/kaggle/working/resume-request.json":
            path = working / path.name
        return original_write_text(path, content, *args, **kwargs)

    monkeypatch.setattr(Path, "rglob", mapped_rglob)
    monkeypatch.setattr(Path, "write_text", mapped_write_text)
    namespace = settings(notebook)
    assert namespace["RESUME_POINTER"].name == "core.bin.json"
    with pytest.raises(ValueError, match="missing or duplicate: hybrid"):
        run(notebook, namespace)
    assert "controller_started" not in namespace
