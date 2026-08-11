from pathlib import Path

import pytest

from latmove_tgn.config import load_config
from latmove_tgn.data.audit import audit_dataset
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
