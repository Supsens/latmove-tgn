"""Regenerate comparison artifacts from local archived evidence without retraining."""

import argparse
import csv
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import polars as pl
import sklearn
from sklearn.metrics import average_precision_score

from results_tgn_jev_study.kev_lanl_detection.run_replay import panel_indices
from results_tgn_jev_study.xgb_tgn_fixed import run_fixed_fusion
from scripts import external_auth_scorecard as scorecard
from scripts import lab_evidence, mentor_results

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = ROOT / "results_final_delivery"
STUDY = Path("results_tgn_jev_study")
PANEL = STUDY / "kev_lanl_detection/panel"
EXTERNAL = STUDY / "external_public"
SPLITS = Path(".build/external-auth-verification-v1/synthetic-auth")
FIXED = STUDY / "xgb_tgn_fixed/test_predictions.parquet"
FLOW_INVENTORY = Path("docs/phase2/evidence/kaggle-task1-20261124/audited-inventory.json")
KEYS = scorecard.KEYS
sha = scorecard.sha

MENTOR_PINS = {
    "focused_flow.csv": "5c155d23d19e818a0d64b43eee58dbc8a91dbc83c9359541ea9395d9e5c299a2",
    "historical_benchmark.csv": "5d0551c20ccce2cb203ef197bbc5be8f9ef5570d465077ca7d3fb29bb269f47b",
    "kev_annotation_proxy.csv": "e7867a59dee6dae6211405cbd7c7d5bdc722a02896d2cb397215469d2b54898e",
    "matched_tgn_fusion.csv": "f6169019367b56dc2eb765ee2a96829b13b4636097fd51291b984a9016da94a9",
    "matched_xgboost_tgn.csv": "058c6837c86775ce58c19119bd50ede627301f477832eda5fc94a877f131a86d",
    "paired_validation.csv": "5e842b3b172cb20d3c6e59957ae71693b098f10b1ec96aeb60a214519068cc71",
}
SUMMARY_PINS = {
    PANEL / "receipt.json": "9a13606be93c20a4dab6a18fc4331bca18becd0ceb13d82fdd151f3f0823149e",
    PANEL / "selection.json": "5a3b359612e24aa7a7090e26c2c221de5eb88d8263f9fcaf52f322080f4452dd",
    STUDY / "kev_matched_logistic/summary.json":
        "c0e7c198080e381900798bdf2320fe02c56bc4190af9ed5f28eaf87c98ec8890",
    STUDY / "logistic_lanl_detection/summary.json":
        "f5904fe5ed25a4daeff5a6ccac342cdb7bd322f71ee3d267ddb2116b7068e84d",
    STUDY / "logistic_lanl_detection/kaggle_matched_download_v2/summary.json":
        "d0979d11f1c54588095fa39acccda6a258899d119e8c7bd4b5647db13600490b",
    EXTERNAL / "scorecard_classical_v1/receipt.json":
        "a12a0abe59be71da64c5a7d68540511220d6410ab6d511496b8304734bf1472f",
}
EXTERNAL_ARMS = (
    "xgboost_supervised", "logistic_frozen_lanl", "logistic", "rarity", "isolation_forest",
)


def checked(path, digest, inputs):
    """Record a verified project-relative source and return its existing path."""
    file = ROOT / path
    if sha(file) != digest:
        raise ValueError(f"archive SHA-256 mismatch: {path.as_posix()}")
    inputs[path.as_posix()] = digest
    return file


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    mentor_results.atomic_write(path, json.dumps(value, indent=2, allow_nan=False) + "\n")


def write_csv(path, rows):
    pl.DataFrame(rows).write_csv(path)


def approx(want, actual, name):
    if not math.isclose(want, actual, abs_tol=1e-12, rel_tol=0):
        raise ValueError(f"metric differs from archived value: {name}")


def read_scores(path, digest, inputs):
    return pl.read_parquet(checked(path, digest, inputs))


def check_keys(frame, rows, positives):
    keys = frame.select(KEYS)
    if (
        keys.height != rows
        or keys["event_id"].n_unique() != rows
        or keys["label"].sum() != positives
        or not keys["label"].is_in([0, 1]).all()
        or any(keys.null_count().row(0))
        or not keys.equals(keys.sort(["timestamp", "event_id"]))
    ):
        raise ValueError(f"invalid chronological split: expected {rows} rows and {positives} positives")
    return keys


def write_coverage(output, mentor):
    with (ROOT / lab_evidence.PER_SEED).open(newline="", encoding="utf-8") as stream:
        old_rows = [
            row for row in csv.DictReader(stream)
            if int(row["alert_budget_per_million"]) == lab_evidence.BUDGET
        ]
    if len(old_rows) != 40:
        raise ValueError("expected forty validated historical model and seed pairs")
    chosen_columns = (
        "run_id", "dataset_hash", "model_name", "seed", "average_precision",
        "precision", "recall", "f1", "achieved_validation_alert_count",
        "achieved_validation_alerts_per_million", "false_alerts_per_million",
    )
    # Preserve source numeric values and original ordering instead of rounding them.
    write_csv(output / "lanl_historical_per_seed.csv", [
        {column: row[column] for column in chosen_columns} for row in old_rows
    ])

    inventory = read_json(ROOT / FLOW_INVENTORY)
    rows = [
        {"run_id": row["run_id"], "status": row["state"], "audit_source": row.get("source")}
        for row in inventory["runs"]
    ]
    count = mentor["flow"]["coverage"]
    if (
        len(rows) != count["registered_focused"]
        or sum(r["status"] == "verified" for r in rows) != count["verified_focused"]
    ):
        raise ValueError("focused flow availability counts do not reconcile")
    write_csv(output / "lanl_flow_coverage.csv", rows)
    all_rows = {row["id"]: row for row in mentor["flow"]["rows"]}
    paired = []
    for seed in inventory["paired_hybrid_mean_seeds"]:
        mean_ap = all_rows[f"tgn_gru_mean-s{seed}"]["average_precision"]
        hybrid_ap = all_rows[f"star_tgn_hybrid-s{seed}"]["average_precision"]
        paired.append({
            "seed": seed,
            "exact_expert_mean_AP": mean_ap,
            "learned_hybrid_AP": hybrid_ap,
            "hybrid_minus_mean_AP": hybrid_ap - mean_ap,
            "no_risk_AP": all_rows[f"star_tgn_hybrid_no_risk-s{seed}"]["average_precision"],
            "no_path_AP": all_rows[f"star_tgn_hybrid_no_path-s{seed}"]["average_precision"],
            "no_sequence_AP": all_rows[f"star_tgn_hybrid_no_sequence-s{seed}"]["average_precision"],
        })
    write_csv(output / "lanl_flow_paired_hybrid.csv", paired)
    return count


def build_external(output, inputs):
    path = EXTERNAL / "scorecard_classical_v1/receipt.json"
    archive = read_json(checked(path, SUMMARY_PINS[path], inputs))
    for entry in archive["input_file_hashes"]:
        path = Path(entry["file"])
        if path.is_absolute():
            # The original receipt used an absolute path only for this portable protocol.
            if path.name != "PROTOCOL.md" or path.parent.name != "external_public":
                raise ValueError("unrecognized absolute external input")
            path = EXTERNAL / "PROTOCOL.md"
        checked(path, entry["sha256"], inputs)
    arm_dir = ROOT / EXTERNAL / "arms/kaggle_classical_download_v1/arms"
    target = output / "external_classical"
    receipt = scorecard.run(ROOT / SPLITS, [
        (arm, arm_dir / arm / "validation_predictions.parquet",
         arm_dir / arm / "test_predictions.parquet")
        for arm in EXTERNAL_ARMS
    ], target)
    if receipt["comparison_sha256"] != archive["comparison_sha256"]:
        raise ValueError("regenerated external classical comparison differs from archive")
    for entry in receipt["input_file_hashes"]:
        entry["file"] = Path(entry["file"]).relative_to(ROOT).as_posix()
    write_json(target / "receipt.json", receipt)
    manifest = read_json(ROOT / SPLITS / "manifest.json")
    missing = receipt["missing_primary_arms"]
    write_csv(output / "external_classical_primary_coverage.csv", [
        {"model": name, "status": "not_in_this_snapshot" if name in missing else "verified"}
        for name in scorecard.PRIMARY
    ])
    return {
        "source": manifest["source"],
        "dataset_hash": manifest["dataset_hash"],
        "sample_sizes": manifest["sample_sizes"],
        "missing_primary_arms_in_classical_snapshot": missing,
        "chain_split_crossings": manifest["audit"]["chain_split_crossings"],
    }


def audit_logistic(output, inputs, reference, fixed_result):
    val_keys = None
    panel_sources = {}
    full = []
    for folder, model, info, key, member_key, column in (
        ("kev_matched_logistic", "logistic_matched_11", "256 fit examples; 11 auth features",
         "result", "artifact_sha256", "logistic_matched_score"),
        ("logistic_lanl_detection", "logistic_supervised_33", "100598 fit examples; 33 auth/flow features",
         "row", "output_sha256", "anomaly_score"),
        ("logistic_lanl_detection/kaggle_matched_download_v2", "logistic_matched_11_hosted",
         "Kaggle reproduction of the matched-11 fit", "result", "artifact_sha256", "logistic_matched_score"),
    ):
        path = STUDY / folder / "summary.json"
        receipt = read_json(checked(path, SUMMARY_PINS[path], inputs))
        if receipt["provenance"]["dataset_hash"] != fixed_result["provenance"]["dataset_hash"]:
            raise ValueError("full-split logistic control used a different dataset")
        members = receipt["provenance"][member_key]
        frames = {
            split: read_scores(STUDY / folder / name, members[name], inputs)
            for split, name in (
                ("validation", "validation_predictions.parquet"), ("test", "test_predictions.parquet")
            )
        }
        val, test = frames["validation"], frames["test"]
        keys = check_keys(val, 100052, 52)
        if val_keys is None:
            val_keys = keys
        if (
            not keys.equals(val_keys)
            or not check_keys(test, 250050, 50).equals(reference.select(KEYS))
            or val["timestamp"].max() >= test["timestamp"].min()
            or not np.isfinite(val[column].to_numpy()).all()
        ):
            raise ValueError(f"full-split row alignment failed: {model}")
        verdict = scorecard.evaluate_scores(
            model, val[column].to_numpy(), test["label"].to_numpy(), test[column].to_numpy(),
            100,
        )
        saved = receipt[key]
        for observed, archived in (
            ("test_AP", "average_precision"), ("tp", "true_alerts"), ("fp", "false_alerts"),
            ("f1", "f1"), ("precision", "precision"), ("recall", "recall"),
            ("validation_alerts", "validation_alerts"), ("threshold", "threshold"),
        ):
            approx(saved[archived], verdict[observed], f"{model}.{observed}")
        if verdict["threshold_rule"] != saved["threshold_semantics"]:
            raise ValueError(f"full-split threshold mismatch: {model}")
        if model.endswith("_hosted"):
            for split, frame in frames.items():
                cached = panel_sources["logistic_matched_11"][split][column].to_numpy()
                if not np.allclose(cached, frame[column].to_numpy(), atol=1e-12, rtol=0):
                    raise ValueError("hosted matched logistic prediction differs from local fit")
        else:
            panel_sources[model] = {
                **frames, "column": column, "information": info
            }
            full.append({**verdict, "training_information": info})
    training = {
        "xgboost_supervised": "Fully supervised XGBoost",
        "tgn": "Archived base TGN",
        "fixed_xgb_tgn": "50:50 validation ECDF percentiles; includes supervised XGBoost",
    }
    for saved in fixed_result["rows"]:
        name = saved["id"].removesuffix("-s42")
        tp, fp = saved["true_alerts"], saved["false_alerts"]
        full.append({
            "model": name, "test_events": 250050, "test_positives": 50,
            "test_prevalence": 50 / 250050, "test_AP": saved["average_precision"],
            "validation_cap": 100, "validation_alerts": saved["validation_alerts"],
            "threshold": saved["threshold"], "threshold_rule": saved["threshold_semantics"],
            "test_alerts": tp + fp, "tp": tp, "fp": fp, "fn": 50 - tp,
            "precision": saved["precision"], "recall": saved["recall"], "f1": saved["f1"],
            "training_information": training[name],
        })
    write_csv(output / "lanl_flow_matched_full.csv", sorted(full, key=lambda r: -r["test_AP"]))
    return panel_sources


def build_panel(output, mentor, inputs):
    metadata = {}
    for name in ("receipt.json", "selection.json"):
        path = PANEL / name
        metadata[name] = read_json(checked(path, SUMMARY_PINS[path], inputs))
    receipt, selection_info = metadata["receipt.json"], metadata["selection.json"]
    selected = read_scores(PANEL / "selection.parquet", selection_info["sha256"], inputs)
    panel = read_scores(PANEL / "predictions.parquet", receipt["sha256"], inputs)
    fixed_result = mentor["xgb_fusion"]
    full = read_scores(FIXED, fixed_result["provenance"]["predictions_sha256"], inputs)
    raw_rebuild = output / "fixed_xgb_tgn_rebuilt" / "test_predictions.parquet"
    if not pl.read_parquet(raw_rebuild).equals(full):
        raise ValueError("reconstructed XGBoost/TGN score vectors differ from archived scores")
    full_keys = check_keys(full, 250050, 50)
    if (
        receipt["dataset_hash"] != fixed_result["provenance"]["dataset_hash"]
        or selection_info["dataset_hash"] != receipt["dataset_hash"]
        or receipt["panel_selection_sha256"] != selection_info["sha256"]
        or not check_keys(panel, 1050, 50).equals(selected)
        or not full_keys[panel_indices(full_keys["label"], 1000, 42)].equals(selected)
    ):
        raise ValueError("frozen panel selection or prediction keys do not match")
    matched = audit_logistic(output, inputs, full, fixed_result)
    arms = [
        ("kev_released", panel, "released_score", "Released head; no LANL fit"),
        ("kev_tuned", panel, "tuned_score", "256 fit examples; 11 auth features; frozen backbone"),
        ("xgboost_supervised", full, "xgboost_score", "Fully supervised XGBoost"),
        ("tgn", full, "tgn_score", "Archived base TGN"),
        ("fixed_xgb_tgn", full, "fixed_hybrid_score", "Contains supervised XGBoost"),
        *((name, source["test"], source["column"], source["information"])
          for name, source in matched.items()),
    ]
    rows = []
    for model, frame, column, info in arms:
        aligned = selected.join(frame.select(*KEYS, column), on=KEYS, how="left",
                                validate="1:1", maintain_order="left")
        scores = aligned[column]
        if scores.null_count() or not np.isfinite(scores.to_numpy()).all():
            raise ValueError(f"missing or invalid panel score for {model}")
        ap = float(average_precision_score(selected["label"].to_numpy(), scores.to_numpy()))
        if model.startswith("kev_"):
            approx(receipt["nonweighted_sampled_panel_ap_only"][model[4:]], ap, model)
        rows.append({
            "model": model, "panel_events": 1050, "panel_positives": 50,
            "panel_average_precision": ap, "training_information": info,
        })
    write_csv(output / "kev_lanl_panel.csv", sorted(rows, key=lambda r: -r["panel_average_precision"]))
    return {
        "protocol": "250050-row retrospective test; all 50 matches plus 1000 random unmatched",
        "selection_sha256": selection_info["sha256"],
        "selection_seed": 42,
        "fit_matched_kev_and_logistic": "same 256 examples and 11 observable auth feature fields",
        "hosted_logistic_prediction_check": "full validation/test keys equal; scores within 1e-12 of local fit",
        "not_available": "full-test Kev ranking and threshold metrics are not present in this offline snapshot",
    }


def run(output):
    output = output.resolve()
    if not output.is_relative_to(DELIVERY.resolve()) or output == DELIVERY.resolve():
        raise ValueError("choose a new output directory inside results_final_delivery")
    if output.relative_to(DELIVERY.resolve()).parts[0].casefold() == "cloud":
        raise ValueError("cloud/ is reserved for provider evidence")
    output.mkdir(parents=True, exist_ok=False)
    inputs = {}
    mentor, errors = mentor_results.build_reports(ROOT, output / "mentor")
    if errors:
        raise ValueError(f"required mentor evidence unavailable: {errors}")
    matched_archives = {}
    for name, expected in MENTOR_PINS.items():
        path = output / "mentor" / name
        if sha(path) != expected:
            raise ValueError(f"regenerated mentor CSV bytes differ from archive: {name}")
        matched_archives[path.relative_to(output).as_posix()] = expected
    for report in mentor.values():
        for source in report["sources"]:
            inputs[source] = sha(ROOT / source)
    fixed_prov = mentor["xgb_fusion"]["provenance"]
    target = output / "fixed_xgb_tgn_rebuilt"
    run_fixed_fusion.run(ROOT, target)
    inputs[fixed_prov["archive_path"]] = fixed_prov["archive_sha256"]
    rebuilt = "fixed_xgb_tgn_rebuilt/comparison.csv"
    if sha(output / rebuilt) != fixed_prov["comparison_csv_sha256"]:
        raise ValueError("reconstructed XGBoost/TGN CSV differs from archive")
    matched_archives[rebuilt] = fixed_prov["comparison_csv_sha256"]
    pilot_weights = STUDY / "kev_pointer_rtx3050_seed42/tuned_pointer_head.safetensors"
    pilot_receipt = read_json(ROOT / pilot_weights.parent / "metrics.json")
    checked(pilot_weights, pilot_receipt["artifact_sha256"][pilot_weights.name], inputs)
    coverage = write_coverage(output, mentor)
    external = build_external(output, inputs)
    archive_csv = "external_classical/comparison.csv"
    matched_archives[archive_csv] = sha(output / archive_csv)
    panel = build_panel(output, mentor, inputs)
    mentor_readme = output / "mentor/README.md"
    text = mentor_readme.read_text(encoding="utf-8")
    # The existing report refers to an app launcher that no longer rebuilds research.
    text = text.replace(
        "Rebuild with `Rebuild-Mentor-Results.cmd` or `Start-Computer-Lab.cmd` in "
        "the parent folder. Neither command retrains the models.",
        "Rebuild using the offline launcher listed in the delivery guide. "
        "Report regeneration does not retrain models.",
    )
    mentor_results.atomic_write(mentor_readme, text)
    output_hashes = {
        path.relative_to(output).as_posix(): sha(path)
        for path in sorted(output.rglob("*")) if path.is_file()
    }
    write_json(output / "provenance.json", {
        "schema": "final_offline_results/v1",
        "scope": "Fixed archived evidence snapshot; no training, deployment or publication.",
        "mentor_verification_scope": {
            "historical": "40 pinned run metric rows recombined into five-seed metrics; no raw prediction rescore",
            "focused_flow": "pinned hosted result-audit checks and confusion-metric arithmetic; no raw rescore for all 19",
            "other_experiments": "recomputed from archived prediction rows; see mentor/provenance.json",
        },
        "byte_identical_to_archive": matched_archives,
        "flow_coverage": coverage,
        "external_classical": external,
        "panel": panel,
        "input_sha256": dict(sorted(inputs.items())),
        "output_sha256": output_hashes,
        "rebuild_code_sha256": sha(Path(__file__)),
        "environment": {
            "python": sys.version.split()[0], "numpy": np.__version__,
            "polars": pl.__version__, "sklearn": sklearn.__version__,
        },
    })
    print(f"Offline results regenerated: {output}")
    print(f"{len(matched_archives)} comparison CSVs byte-identical to the archived releases.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New directory under results_final_delivery")
    args = parser.parse_args()
    target = args.out or DELIVERY / "rebuilds" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    try:
        run(target)
    except (OSError, ValueError, KeyError, pl.exceptions.PolarsError) as exc:
        print(f"Rebuild did not finish: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
