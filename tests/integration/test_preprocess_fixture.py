import json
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
    assert first.split_benign_counts == {"train": 1, "validation": 1, "test": 2}
    assert first.split_positive_counts == {"train": 0, "validation": 0, "test": 2}
    assert first.labelled_event_count == 2
    assert first.event_id_hashes == second.event_id_hashes
    assert first.parquet_hashes == second.parquet_hashes
    assert first.dataset_hash == second.dataset_hash
    assert audit_dataset(first.output_dir).passed

    manifest = json.loads(
        (first.output_dir / "subset_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["selection"] == {
        "benign_cap_rule": "max_*_events limit benign rows only",
        "benign_rule": (
            "event_id modulo benign_stride equals zero, subject to per-split benign cap"
        ),
        "horizon": "[0, end_time_seconds)",
            "positive_rule": (
                "retain every unique published red-team key with exactly one "
                "authentication match without consuming benign capacity; exclude "
                "unmatched keys in the eligible LogOn horizon and ambiguous keys"
            ),
        "scope": "deterministic enriched case-control subset",
    }
    assert manifest["split_benign_counts"] == {
        "train": 1,
        "validation": 1,
        "test": 2,
    }
    assert manifest["split_positive_counts"] == {
        "train": 0,
        "validation": 0,
        "test": 2,
    }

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


def test_audit_rejects_parquet_byte_tampering_without_row_id_changes(
    tmp_path: Path,
) -> None:
    manifest = preprocess_lanl(config_for(tmp_path))
    test_path = manifest.output_dir / "test.parquet"
    frame = pl.read_parquet(test_path).with_columns(
        (pl.col("feature_pair_count") + 1.0).alias("feature_pair_count")
    )
    frame.write_parquet(test_path, compression="zstd")

    report = audit_dataset(manifest.output_dir)

    assert not report.passed
    assert "test Parquet fingerprint mismatch" in report.errors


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


def test_future_red_team_key_cannot_change_earlier_benign_rows_or_features(
    tmp_path: Path,
) -> None:
    auth_path = tmp_path / "auth.txt"
    auth_path.write_text(
        "\n".join(
            (
                "1,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "6,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "7,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "11,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "12,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "18,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "20,U2@DOM1,U2@DOM1,C2,C3,Kerberos,Network,LogOn,Success",
                "26,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "28,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "30,U3@DOM1,U3@DOM1,C3,C4,Kerberos,Network,LogOn,Success",
                "40,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    redteam_path = tmp_path / "redteam.txt"
    base = load_config(Path("configs/dev.yaml"))
    subset = base.subset.model_copy(
        update={
            "end_time_seconds": 41,
            "benign_stride": 2,
        }
    )
    split = base.split.model_copy(update={"train_end": 5, "validation_end": 10})

    def run(keys: str, output_name: str) -> pl.DataFrame:
        redteam_path.write_text(keys, encoding="utf-8")
        dataset = base.dataset.model_copy(
            update={
                "auth_path": auth_path,
                "redteam_path": redteam_path,
                "processed_dir": tmp_path / output_name,
            }
        )
        preprocess_lanl(
            base.model_copy(update={"dataset": dataset, "subset": subset, "split": split})
        )
        return pl.read_parquet(dataset.processed_dir / "test.parquet").filter(
            pl.col("timestamp") < 30
        )

    without_future = run("20,U2@DOM1,C2,C3\n", "without-future")
    with_future = run(
        "20,U2@DOM1,C2,C3\n30,U3@DOM1,C3,C4\n",
        "with-future",
    )

    assert without_future.to_dicts() == with_future.to_dicts()


def test_fixed_horizon_is_half_open_and_reports_unavailable_label(
    tmp_path: Path,
) -> None:
    auth_path = tmp_path / "auth.txt"
    auth_path.write_text(
        "\n".join(
            (
                "1,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "17,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "20,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "41,U2@DOM1,U2@DOM1,C2,C3,Kerberos,Network,LogOn,Success",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    redteam_path = tmp_path / "redteam.txt"
    redteam_path.write_text("41,U2@DOM1,C2,C3\n", encoding="utf-8")
    base = load_config(Path("configs/dev.yaml"))
    dataset = base.dataset.model_copy(
        update={
            "auth_path": auth_path,
            "redteam_path": redteam_path,
            "processed_dir": tmp_path / "processed",
        }
    )
    subset = base.subset.model_copy(update={"end_time_seconds": 41})

    manifest = preprocess_lanl(
        base.model_copy(update={"dataset": dataset, "subset": subset})
    )
    payload = json.loads(
        (manifest.output_dir / "subset_manifest.json").read_text(encoding="utf-8")
    )

    assert pl.read_parquet(manifest.output_dir / "test.parquet")[
        "timestamp"
    ].max() < 41
    assert payload["redteam_join"]["unmatched_unique_keys"] == 1
    assert payload["redteam_join"]["labelled_auth_rows"] == 0


def test_ambiguous_authentication_match_is_excluded_and_reported(
    tmp_path: Path,
) -> None:
    auth_path = tmp_path / "auth.txt"
    auth_path.write_text(
        "\n".join(
            (
                "1,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "17,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "20,U2@DOM1,U2@DOM1,C2,C3,NTLM,Network,LogOn,Fail",
                "20,U2@DOM1,U2@DOM1,C2,C3,NTLM,Network,LogOn,Fail",
                "25,U3@DOM1,U3@DOM1,C3,C4,Kerberos,Network,LogOn,Success",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    redteam_path = tmp_path / "redteam.txt"
    redteam_path.write_text("20,U2@DOM1,C2,C3\n", encoding="utf-8")
    base = load_config(Path("configs/dev.yaml"))
    dataset = base.dataset.model_copy(
        update={
            "auth_path": auth_path,
            "redteam_path": redteam_path,
            "processed_dir": tmp_path / "processed",
        }
    )

    manifest = preprocess_lanl(base.model_copy(update={"dataset": dataset}))
    payload = json.loads(
        (manifest.output_dir / "subset_manifest.json").read_text(encoding="utf-8")
    )
    selected = pl.concat(
        [
            pl.read_parquet(manifest.output_dir / f"{split}.parquet")
            for split in ("train", "validation", "test")
        ]
    )

    assert selected.filter(pl.col("timestamp") == 20).is_empty()
    assert payload["redteam_join"]["ambiguous_unique_keys"] == 1
    assert payload["redteam_join"]["ambiguous_auth_rows"] == 2
    assert payload["redteam_join"]["labelled_auth_rows"] == 0


def test_positive_rows_do_not_consume_the_per_split_benign_cap(tmp_path: Path) -> None:
    auth_path = tmp_path / "auth.txt"
    auth_path.write_text(
        "\n".join(
            (
                "1,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "6,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "7,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "11,U2@DOM1,U2@DOM1,C2,C3,Kerberos,Network,LogOn,Success",
                "12,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
                "14,U3@DOM1,U3@DOM1,C3,C4,Kerberos,Network,LogOn,Success",
                "16,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    redteam_path = tmp_path / "redteam.txt"
    base = load_config(Path("configs/dev.yaml"))
    subset = base.subset.model_copy(
        update={
            "benign_stride": 2,
            "max_test_events": 1,
        }
    )
    split = base.split.model_copy(update={"train_end": 5, "validation_end": 10})

    def run(keys: str, output_name: str) -> tuple[list[int], dict[str, object]]:
        redteam_path.write_text(keys, encoding="utf-8")
        dataset = base.dataset.model_copy(
            update={
                "auth_path": auth_path,
                "redteam_path": redteam_path,
                "processed_dir": tmp_path / output_name,
            }
        )
        preprocess_lanl(
            base.model_copy(update={"dataset": dataset, "subset": subset, "split": split})
        )
        frame = pl.read_parquet(dataset.processed_dir / "test.parquet")
        benign_ids = (
            frame.filter(pl.col("label") == 0)["event_id"].cast(pl.Int64).to_list()
        )
        manifest = json.loads(
            (dataset.processed_dir / "subset_manifest.json").read_text(encoding="utf-8")
        )
        return benign_ids, manifest

    without_earlier, _ = run("14,U3@DOM1,C3,C4\n", "without-earlier-positive")
    with_earlier, manifest = run(
        "11,U2@DOM1,C2,C3\n11,U2@DOM1,C2,C3\n14,U3@DOM1,C3,C4\n",
        "with-earlier-positive",
    )

    assert without_earlier == [4]
    assert with_earlier == without_earlier
    assert manifest["split_counts"] == {"train": 1, "validation": 1, "test": 3}
    assert manifest["split_benign_counts"] == {
        "train": 1,
        "validation": 1,
        "test": 1,
    }
    assert manifest["split_positive_counts"] == {
        "train": 0,
        "validation": 0,
        "test": 2,
    }
    assert manifest["redteam_label_rows"] == {
        "raw": 3,
        "unique_keys": 2,
        "duplicate_rows": 1,
    }
    assert manifest["redteam_join"] == {
        "matched_unique_keys": 2,
        "unmatched_unique_keys": 0,
        "ambiguous_unique_keys": 0,
        "ambiguous_auth_rows": 0,
        "labelled_auth_rows": 2,
        "policy": (
            "evaluate only published unique keys with exactly one authentication "
            "match; exclude unmatched in the eligible LogOn horizon and ambiguous keys"
        ),
    }
    assert manifest["selection"]["benign_cap_rule"] == (
        "max_*_events limit benign rows only"
    )
