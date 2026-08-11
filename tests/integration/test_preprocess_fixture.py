from pathlib import Path

import polars as pl

from latmove_tgn.config import load_config
from latmove_tgn.data.audit import audit_dataset
from latmove_tgn.data.preprocess import preprocess_lanl


def config_for(tmp_path: Path):
    config = load_config(Path("configs/dev.yaml"))
    dataset = config.dataset.model_copy(
        update={"processed_dir": tmp_path / "processed"}
    )
    return config.model_copy(update={"dataset": dataset})


def test_fixture_preprocess_is_deterministic_and_audited(tmp_path: Path) -> None:
    first_config = config_for(tmp_path / "first")
    second_config = config_for(tmp_path / "second")
    first = preprocess_lanl(first_config)
    second = preprocess_lanl(second_config)

    assert first.event_count == 6
    assert first.split_counts == {"train": 1, "validation": 1, "test": 4}
    assert first.labelled_event_count == 2
    assert first.event_id_hashes == second.event_id_hashes
    assert audit_dataset(first.output_dir).passed

    test_frame = pl.read_parquet(first.output_dir / "test.parquet")
    assert test_frame["event_id"].to_list() == [2, 3, 4, 5]
    assert test_frame["label"].sum() == 2
    assert all(name.startswith("feature_") for name in first.feature_columns)


def test_audit_rejects_duplicate_event_id(tmp_path: Path) -> None:
    manifest = preprocess_lanl(config_for(tmp_path))
    test_path = manifest.output_dir / "test.parquet"
    frame = pl.read_parquet(test_path)
    pl.concat([frame, frame.head(1)]).write_parquet(test_path)
    report = audit_dataset(manifest.output_dir)
    assert not report.passed
    assert any("duplicate event_id" in error for error in report.errors)


def test_features_use_only_the_deterministically_selected_history(tmp_path: Path) -> None:
    auth_path = tmp_path / "auth.txt"
    redteam_path = tmp_path / "redteam.txt"
    auth_path.write_text(
        "\n".join(
            (
                "1,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "2,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "3,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "10,U2@DOM1,U2@DOM1,C2,C3,Kerberos,Network,LogOn,Success",
                "11,U3@DOM1,U3@DOM1,C3,C4,Kerberos,Network,LogOn,Success",
                "20,U4@DOM1,U4@DOM1,C4,C5,Kerberos,Network,LogOn,Success",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    redteam_path.write_text("20,U4@DOM1,C4,C5\n", encoding="utf-8")
    base = load_config(Path("configs/dev.yaml"))
    dataset = base.dataset.model_copy(
        update={
            "auth_path": auth_path,
            "redteam_path": redteam_path,
            "processed_dir": tmp_path / "processed",
        }
    )
    subset = base.subset.model_copy(update={"benign_stride": 2})
    split = base.split.model_copy(update={"train_end": 5, "validation_end": 15})
    config = base.model_copy(
        update={"dataset": dataset, "subset": subset, "split": split}
    )

    preprocess_lanl(config)

    train = pl.read_parquet(dataset.processed_dir / "train.parquet")
    assert train["event_id"].to_list() == [0, 2]
    assert train["feature_pair_count"].to_list() == [0.0, 1.0]
