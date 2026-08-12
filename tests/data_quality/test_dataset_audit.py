import json
from pathlib import Path

import pytest

from latmove_tgn.config import load_config
from latmove_tgn.data.audit import audit_dataset
from latmove_tgn.data.identity import dataset_identity_hash
from latmove_tgn.data.preprocess import preprocess_lanl


@pytest.mark.data
def test_tracked_fixture_passes_dataset_audit(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    manifest = preprocess_lanl(config.model_copy(update={"dataset": dataset}))
    report = audit_dataset(manifest.output_dir)
    assert report.passed, report.errors


@pytest.mark.data
def test_dataset_audit_rejects_inconsistent_redteam_reconciliation(
    tmp_path: Path,
) -> None:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    manifest = preprocess_lanl(config.model_copy(update={"dataset": dataset}))
    manifest_path = manifest.output_dir / "subset_manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["redteam_join"]["labelled_auth_rows"] = 99
    payload["dataset_hash"] = dataset_identity_hash(payload)
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    report = audit_dataset(manifest.output_dir)

    assert "red-team labelled authentication row count mismatch" in report.errors
