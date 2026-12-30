import json
from hashlib import sha256
from pathlib import Path
from shutil import copyfile

import polars as pl
import pytest

from scripts import lab_evidence
from scripts.lab_evidence import (
    LabEvidenceError,
    load_benchmark,
    load_corrected_control,
    load_lab_evidence,
)

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = Path("results_final_matrix/lanl")
PILOT = Path("results_tgn_jev_study/robustness_cpu")


def copy_sources(destination: Path, paths: list[Path]) -> None:
    for path in paths:
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / path, target)


def test_historical_comparison_keeps_all_eight_methods_at_one_operating_point() -> None:
    evidence = load_lab_evidence(ROOT)
    benchmark = evidence["benchmark"]
    assert benchmark["seeds"] == [42, 43, 44, 45, 46]
    assert benchmark["alert_budget_per_million"] == 1_000
    assert benchmark["ap_wins_over_graphsage"] == 2
    assert benchmark["paired_seed_count"] == 5
    assert benchmark["sample_sizes"] == {
        "training_events": 25_000,
        "validation_events": 100_000,
        "test_events": 100_700,
        "test_positives": 700,
    }
    rows = {row["id"]: row for row in benchmark["rows"]}
    assert rows.keys() == {
        "rarity",
        "isolation_forest",
        "gru",
        "graphsage",
        "tgn",
        "tgn_no_time",
        "tgn_no_memory",
        "tgn_no_edge_features",
    }
    assert len(benchmark["rows"]) == 8
    assert max(rows, key=lambda key: rows[key]["average_precision"]) == "gru"
    assert max(rows, key=lambda key: rows[key]["f1"]) == "tgn"
    assert rows["gru"]["average_precision"] == pytest.approx(0.14579970206962461)
    assert rows["tgn"]["f1"] == pytest.approx(0.07889979741312138)
    assert rows["tgn"]["precision"] == pytest.approx(0.20576923076923076)
    assert rows["tgn"]["recall"] == pytest.approx(0.05057142857142856)
    assert all(row["roc_auc"] is None for row in rows.values())
    json.dumps(evidence, allow_nan=False)


def test_corrected_feature_control_is_a_separate_validation_only_pilot() -> None:
    pilot = load_lab_evidence(ROOT)["corrected_control"]
    assert pilot["verification_mode"] == "per_event"
    assert pilot["sample_sizes"] == {
        "training_events": 3000,
        "validation_events": 3064,
        "validation_positives": 52,
        "epochs": 1,
    }
    assert [row["seed"] for row in pilot["seeds"]] == [42, 43, 44, 45, 46]
    assert sum(row["delta_ap"] > 0 for row in pilot["seeds"]) == 4
    assert pilot["seeds"][-1]["delta_ap"] == pytest.approx(-0.016515192901751297)
    assert pilot["means"] == pytest.approx(
        {
            "reused_ap": 0.10520273112911471,
            "recomputed_ap": 0.21433569575839634,
            "delta_ap": 0.10913296462928163,
        }
    )


def test_historical_paired_ap_retains_seed_level_model_variation() -> None:
    paired = load_benchmark(ROOT)["paired_ap"]

    assert [row["seed"] for row in paired] == [42, 43, 44, 45, 46]
    assert paired[2] == pytest.approx(
        {
            "seed": 44,
            "tgn_ap": 0.3640479572530116,
            "graphsage_ap": 0.0330557200395701,
            "gru_ap": 0.1974471309642411,
        }
    )
    assert [row["seed"] for row in paired if row["tgn_ap"] > row["graphsage_ap"]] == [43, 44]


def test_missing_aggregate_reports_can_be_rebuilt_from_saved_evidence(tmp_path: Path) -> None:
    history = HISTORICAL / "lanl_per_seed_all.csv"
    receipts = [PILOT / f"seed{seed}/receipt.json" for seed in range(42, 47)]
    copy_sources(tmp_path, [history, *receipts])

    evidence = load_lab_evidence(tmp_path)

    assert history.as_posix() in evidence["benchmark"]["sources"]
    assert all(path.as_posix() in evidence["corrected_control"]["sources"] for path in receipts)
    assert evidence["corrected_control"]["verification_mode"] == "archive_only"
    assert evidence["benchmark"]["rows"][2]["average_precision"] == pytest.approx(0.145799702)
    assert evidence["corrected_control"]["means"]["recomputed_ap"] == pytest.approx(0.214335696)


def test_alternate_ranking_receipt_preserves_the_paired_ap_tally(tmp_path: Path) -> None:
    backup = HISTORICAL / "lanl_per_seed_means.csv"
    copy_sources(tmp_path, [HISTORICAL / "lanl_final_summary.csv", backup, PILOT / "summary.json"])

    benchmark = load_lab_evidence(tmp_path)["benchmark"]

    assert backup.as_posix() in benchmark["sources"]
    assert benchmark["ap_wins_over_graphsage"] == 2
    assert benchmark["paired_seed_count"] == 5


def test_missing_benchmark_evidence_fails_visibly(tmp_path: Path) -> None:
    with pytest.raises(LabEvidenceError, match=r"Historical LANL benchmark evidence.*missing"):
        load_lab_evidence(tmp_path)


def test_corrupted_preferred_source_does_not_fall_back_silently(tmp_path: Path) -> None:
    summary = HISTORICAL / "lanl_final_summary.csv"
    copy_sources(tmp_path, [summary, HISTORICAL / "lanl_per_seed_all.csv"])
    with (tmp_path / summary).open("ab") as handle:
        handle.write(b"\n")

    with pytest.raises(LabEvidenceError, match=r"lanl_final_summary\.csv.*checksum mismatch"):
        load_lab_evidence(tmp_path)


def test_missing_pilot_evidence_fails_visibly(tmp_path: Path) -> None:
    copy_sources(tmp_path, [HISTORICAL / "lanl_per_seed_all.csv"])
    with pytest.raises(LabEvidenceError, match=r"corrected-feature.*missing"):
        load_lab_evidence(tmp_path)


def test_each_evidence_section_can_be_loaded_without_the_other(tmp_path: Path) -> None:
    historical_root = tmp_path / "historical"
    pilot_root = tmp_path / "pilot"
    copy_sources(historical_root, [HISTORICAL / "lanl_per_seed_all.csv"])
    copy_sources(pilot_root, [PILOT / "summary.json"])

    assert load_benchmark(historical_root)["ap_wins_over_graphsage"] == 2
    assert load_corrected_control(pilot_root)["means"]["delta_ap"] == pytest.approx(0.1091329646)


def pilot_score_sources() -> list[Path]:
    return [
        PILOT / f"seed{seed}" / name
        for seed in range(42, 47)
        for name in ("receipt.json", "training_ids.parquet", "validation_predictions.parquet")
    ]


def test_corrected_ap_is_recomputed_read_only_without_summary_or_weights(tmp_path: Path) -> None:
    artifacts = pilot_score_sources()
    copy_sources(tmp_path, artifacts)

    pilot = load_corrected_control(tmp_path)

    assert pilot["verification_mode"] == "per_event"
    assert set(pilot["sources"]) == {path.as_posix() for path in artifacts}
    assert pilot["seeds"][2]["recomputed_ap"] == pytest.approx(0.28394644399100955)
    assert set(path.relative_to(tmp_path) for path in tmp_path.rglob("*") if path.is_file()) == set(
        artifacts
    )


def test_partial_score_archive_is_not_treated_as_a_complete_audit(tmp_path: Path) -> None:
    copy_sources(tmp_path, [PILOT / "summary.json", *pilot_score_sources()[:-1]])

    with pytest.raises(LabEvidenceError, match=r"seed46/validation_predictions\.parquet.*missing"):
        load_corrected_control(tmp_path)


def test_changed_raw_scores_fail_even_with_a_valid_summary(tmp_path: Path) -> None:
    copy_sources(tmp_path, [PILOT / "summary.json", *pilot_score_sources()])
    changed = tmp_path / PILOT / "seed43/validation_predictions.parquet"
    with changed.open("ab") as handle:
        handle.write(b"changed")

    with pytest.raises(LabEvidenceError, match=r"seed43/validation_predictions\.parquet.*checksum"):
        load_corrected_control(tmp_path)


@pytest.mark.parametrize(
    ("column", "expression", "error"),
    [
        ("timestamp", pl.col("timestamp") + 1, "ordered validation rows"),
        ("recomputed_features", pl.lit(0.5), "AP does not match"),
    ],
)
def test_raw_score_audit_checks_contents_after_digest_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, column: str, expression: pl.Expr, error: str
) -> None:
    copy_sources(tmp_path, pilot_score_sources())
    seed = tmp_path / PILOT / "seed43"
    predictions = seed / "validation_predictions.parquet"
    pl.read_parquet(predictions).with_columns(expression.alias(column)).write_parquet(predictions)
    receipt_file = seed / "receipt.json"
    receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
    receipt["artifacts"][predictions.name] = sha256(predictions.read_bytes()).hexdigest()
    receipt_bytes = json.dumps(receipt).encode("utf-8")
    receipt_file.write_bytes(receipt_bytes)
    # The fixture's updated receipt is trusted so this reaches the independent checks.
    monkeypatch.setitem(
        lab_evidence.FILE_DIGESTS,
        receipt_file.relative_to(tmp_path).as_posix(),
        sha256(receipt_bytes).hexdigest(),
    )

    with pytest.raises(LabEvidenceError, match=error):
        load_corrected_control(tmp_path)
