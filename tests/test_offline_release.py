"""Distribution boundaries: a mentor receives runnable code, never an analyst's state."""

import json
from pathlib import Path
import sys

import pytest

from scripts.build_offline_tracepoint import application_files

ROOT = Path(__file__).resolve().parents[1]


def test_distribution_includes_evidence_and_model_but_never_the_paper_or_user_state():
    entries = dict(application_files(ROOT))
    assert json.loads(entries["demo/ops-data/seed.json"].read_text())["schema"] == 1
    assert entries["artifacts/windows-trained-prototype/bundle/model.pt"].stat().st_size > 1000
    assert entries["demo/ops-console/index.html"].is_file()
    assert "scripts/tracepoint_import.py" in entries
    for name in entries:
        assert not name.endswith((".sqlite", ".sqlite3", ".pdf", ".ipynb", ".env"))
        assert not name.startswith(("results", "runtime/", ".build/", "paper/"))
        assert "ops-console/tests/" not in name


def test_shadow_release_exposes_only_canonical_detector_and_public_demo():
    entries = dict(application_files(ROOT))
    assert {key for key in entries if key.startswith("artifacts/shadow/")} == {
        "artifacts/shadow/model/model.json", "artifacts/shadow/model/weights.npz",
        "artifacts/shadow/demo.jsonl"}
    assert entries["shadow_runtime/network.py"] == (
        ROOT / "results_final_delivery/supervised_temporal_shadow/network.py")
    assert entries["artifacts/shadow/model/weights.npz"] == (
        ROOT / "results_final_delivery/supervised_temporal_shadow_v1/model/weights.npz")
    assert "OPEN-SHADOW.cmd" in entries and "scripts/tracepoint_shadow_score.py" in entries
    assert not any(s.endswith((".parquet", "study.py", "rules.json")) for s in entries)


def test_shadow_wheel_inventory_contains_only_pinned_polars_and_both_licenses():
    from scripts.build_offline_tracepoint import shadow_wheel_files
    source = Path(sys.prefix) / "Lib/site-packages"
    if sys.platform != "win32" or not (source/"polars-1.43.2.dist-info/RECORD").exists():
        pytest.skip("Windows release-build source required")
    entries = dict(shadow_wheel_files(source))
    names = {name.removeprefix("engine/Lib/site-packages/") for name in entries}
    assert {name.split("/")[0] for name in names} == {"polars", "_polars_runtime_32",
        "polars-1.43.2.dist-info", "polars_runtime_32-1.43.2.dist-info"}
    assert {"_polars_runtime_32/_polars_runtime.pyd","polars-1.43.2.dist-info/licenses/LICENSE",
            "polars_runtime_32-1.43.2.dist-info/licenses/LICENSE"} <= names
    assert not any("__pycache__" in name or name.endswith(".pth") for name in names)


def test_shadow_wheel_inventory_rejects_altered_record(tmp_path):
    from scripts.build_offline_tracepoint import shadow_wheel_files
    meta = tmp_path / "polars-1.43.2.dist-info"
    meta.mkdir()
    (meta/"RECORD").write_text("../private,sha256=bad,1\n")
    with pytest.raises(ValueError, match="RECORD"):
        list(shadow_wheel_files(tmp_path))


def test_shadow_verifier_rejects_partial_demo_or_noncanonical_checkpoint():
    from scripts.verify_offline_tracepoint import verify_shadow_summary
    reference = {"events":96, "timestamp_groups":34, "flags":0, "model_metadata_sha256":"a"*64,
                 "model_sha256":"b"*64, "model_origin":"pinned release", "state_initialization":"cold",
                 "purpose":"historical LANL training-slice replay; not incident validation",
                 "threshold":.7659397125244141, "threshold_semantics":"inclusive",
                 "demo_sha256_lf":"13ccf5d3e78fa4b02f677b9f9ed11c1bc9bf811a7cb2439bf631eb0158a14f82"}
    verify_shadow_summary(reference, metadata_sha="a"*64, weights_sha="b"*64)
    for change in ({"events":95}, {"model_sha256":"c"*64}):
        with pytest.raises(ValueError):
            verify_shadow_summary(dict(reference, **change), metadata_sha="a"*64, weights_sha="b"*64)
