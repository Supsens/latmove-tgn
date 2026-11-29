import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from latmove_tgn.config import load_config
from latmove_tgn.data.audit import audit_dataset
from latmove_tgn.data.identity import dataset_identity_hash
from latmove_tgn.data.preprocess import preprocess_lanl
from scripts.audit_dataset import app


@pytest.mark.data
def test_tracked_fixture_passes_dataset_audit(tmp_path: Path) -> None:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    manifest = preprocess_lanl(config.model_copy(update={"dataset": dataset}))
    report = audit_dataset(manifest.output_dir)
    assert report.passed, report.errors
    assert report.redteam_label_rows == {
        "raw": 2,
        "unique_keys": 2,
        "duplicate_rows": 0,
    }
    assert report.redteam_join["matched_unique_keys"] == 2
    assert report.redteam_join["labelled_auth_rows"] == 2

    config_path = tmp_path / "audit-config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            config.model_copy(update={"dataset": dataset}).model_dump(mode="json")
        ),
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["--config", str(config_path)])
    assert result.exit_code == 0, result.output
    assert "redteam_label_rows={'raw': 2" in result.output
    assert "'matched_unique_keys': 2" in result.output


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

    assert "red-team reconciliation is invalid" in report.errors


@pytest.mark.data
def test_dataset_audit_reports_missing_reconciliation_instead_of_crashing(
    tmp_path: Path,
) -> None:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    manifest = preprocess_lanl(config.model_copy(update={"dataset": dataset}))
    manifest_path = manifest.output_dir / "subset_manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload.pop("redteam_join")
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    report = audit_dataset(manifest.output_dir)

    assert not report.passed
    assert "red-team reconciliation is invalid" in report.errors
    assert "manifest dataset identity mismatch" in report.errors


@pytest.mark.data
@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("matched_unique_keys", True),
        ("unmatched_unique_keys", -1),
        ("ambiguous_unique_keys", 0.5),
    ),
)
def test_dataset_audit_rejects_noninteger_or_negative_reconciliation_counts(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    manifest = preprocess_lanl(config.model_copy(update={"dataset": dataset}))
    manifest_path = manifest.output_dir / "subset_manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["redteam_join"][field] = value
    payload["dataset_hash"] = dataset_identity_hash(payload)
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    report = audit_dataset(manifest.output_dir)

    assert "red-team reconciliation is invalid" in report.errors
