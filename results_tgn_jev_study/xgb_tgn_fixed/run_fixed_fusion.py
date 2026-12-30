"""Evaluate the registered fixed XGBoost + TGN mean on the pinned score archive."""

import argparse
import csv
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import polars as pl
import sklearn
from sklearn.metrics import average_precision_score

HERE = Path(__file__).resolve().parent
ARCHIVE = Path("artifacts/portable/flow-controls-s42-slice03-output-v1/latmove-output") / (
    "snapshot-1795509142957390585-c0960f36accd.bin"
)
ARCHIVE_SHA = "c0960f36accd214ff0df33b3c42d37fcaeb500b5392528e222dc365c79e5a86b"
AUDIT = (Path("docs/phase2/evidence/notebook-20261115")
         / "flow-report-seed42-complete/result-audit.json")
AUDIT_SHA = "9f4964f49aeedab3741d340707fe5fb504785cbc535374d03914a3ffb9527d91"
PLAN = HERE / "PLAN-2026-11-24.md"
PLAN_SHA = "1b882fb425ebee2ea37d0dd3aac04ac6d008bc0fc1d1613fc6a720302aaf21b4"
DATASET_SHA = "57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f"
COMPLETION_HASHES = {
    "xgboost_supervised-s42": "6fd3af7234a240d4efeb832886dd29d0fcd1639635f9ee894eef3744ec4dfd9f",
    "tgn-s42": "8ac3115675b6174926705d34e363bbd1529e07768ecc6916e8643f9f1ca557b6",
}
SAMPLE_SIZES = {
    "validation_events": 100_052, "validation_labeled_positives": 52,
    "test_events": 250_050, "test_labeled_positives": 50,
    "test_negative_labeled_events": 250_000,
}
KEYS = ("event_id", "timestamp", "label")
BUDGET = 1000


def validation_percentiles(validation, observations):
    if not len(validation) or not np.isfinite(validation).all():
        raise ValueError("Invalid validation scores")
    if not np.isfinite(observations).all():
        raise ValueError("Invalid observation scores")
    return np.searchsorted(np.sort(validation), observations, side="right") / len(validation)


def fixed_fusion(xgb_validation, tgn_validation, xgb_scores, tgn_scores):
    if xgb_scores.shape != tgn_scores.shape:
        raise ValueError("Cannot fuse unaligned score arrays")
    return .5 * (validation_percentiles(xgb_validation, xgb_scores)
                 + validation_percentiles(tgn_validation, tgn_scores))


def choose_threshold(validation, target_count):
    if not 0 < target_count <= len(validation) or not np.isfinite(validation).all():
        raise ValueError("Invalid validation threshold inputs")
    cutoff = float(np.sort(validation)[-target_count])
    inclusive = int(np.count_nonzero(validation >= cutoff))
    if inclusive <= target_count:
        return cutoff, "inclusive", inclusive
    return cutoff, "strict", int(np.count_nonzero(validation > cutoff))


def check_alignment(left, right, expected_count):
    a, b = left.select(KEYS), right.select(KEYS)
    if (a.height != expected_count or a["event_id"].n_unique() != expected_count
            or sum(a.null_count().row(0)) or not a["timestamp"].is_sorted() or not a.equals(b)):
        raise ValueError("Prediction files do not align in chronological event IDs and labels")


def _alert(scores, threshold, semantics):
    if semantics == "inclusive":
        return scores >= threshold
    if semantics == "strict":
        return scores > threshold
    raise ValueError("Unknown threshold semantics")


def evaluate(labels, scores, threshold, semantics):
    truth = labels == 1
    flags = _alert(scores, threshold, semantics)
    tp = int(np.count_nonzero(truth & flags))
    fp = int(np.count_nonzero(~truth & flags))
    positives = int(np.count_nonzero(truth))
    negatives = len(labels) - positives
    return {
        "average_precision": float(average_precision_score(labels, scores)),
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / positives,
        "f1": (2 * tp) / (tp + fp + positives),
        "true_alerts": tp, "false_alerts": fp,
        "false_alerts_per_million": fp * 1_000_000 / negatives,
        "test_alerts_per_million": (tp + fp) * 1_000_000 / len(labels),
    }


def _sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _member(archive, name, digest):
    data = archive.read(name)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Snapshot member SHA-256 mismatch: {name}")
    return data


def _load(root):
    if _sha(PLAN) != PLAN_SHA or _sha(root / ARCHIVE) != ARCHIVE_SHA:
        raise ValueError("Frozen plan or original snapshot SHA-256 mismatch")
    if _sha(root / AUDIT) != AUDIT_SHA:
        raise ValueError("Archived seed-42 audit SHA-256 mismatch")
    audited = {r["run_id"]: r for r in json.loads((root / AUDIT).read_bytes())["verified_runs"]}
    models, hashes = {}, {}
    with zipfile.ZipFile(root / ARCHIVE) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Ambiguous duplicate archive member")
        for arm, marker_hash in COMPLETION_HASHES.items():
            prefix = f"evidence/results/lanl-flow/runs/{arm}/"
            if audited[arm]["complete_sha256"] != marker_hash:
                raise ValueError(f"Completion identity not confirmed by seed-42 audit: {arm}")
            complete = json.loads(_member(archive, prefix + "complete.json", marker_hash))
            hashes[prefix + "complete.json"] = marker_hash
            members = {}
            for name in ("manifest.json", "validation_scores.parquet", "scores.parquet"):
                digest = complete["artifact_hashes"][name]
                members[name] = _member(archive, prefix + name, digest)
                hashes[prefix + name] = digest
            manifest = json.loads(members["manifest.json"])
            if (manifest["run_id"] != arm or manifest["seed"] != 42
                    or complete["seed"] != 42 or complete["model"] != manifest["model_name"]
                    or manifest["dataset_hash"] != DATASET_SHA
                    or manifest["configured_alert_budget_per_million"] != BUDGET
                    or manifest["metrics"] != complete["metrics"]):
                raise ValueError(f"Model/protocol identity mismatch: {arm}")
            models[arm] = (
                manifest, audited[arm],
                pl.read_parquet(io.BytesIO(members["validation_scores.parquet"])),
                pl.read_parquet(io.BytesIO(members["scores.parquet"])),
            )
    return models, hashes


def run(root, output):
    models, hashes = _load(root)
    xgb_id, tgn_id = COMPLETION_HASHES
    xgb_manifest, xgb_audit, xv, xt = models[xgb_id]
    tgn_manifest, tgn_audit, tv, tt = models[tgn_id]
    check_alignment(xv, tv, SAMPLE_SIZES["validation_events"])
    check_alignment(xt, tt, SAMPLE_SIZES["test_events"])
    for frame in (xv, tv, xt, tt):
        scores = frame["anomaly_score"].to_numpy()
        if not np.isfinite(scores).all() or not np.logical_and(scores >= 0, scores <= 1).all():
            raise ValueError("Non-finite or out-of-range raw score")
        if set(frame["label"].unique().to_list()) != {0, 1}:
            raise ValueError("Expected exactly the two archived label values")
    if (not xt.select("source", "destination").equals(tt.select("source", "destination"))
            or xv["label"].sum() != SAMPLE_SIZES["validation_labeled_positives"]
            or xt["label"].sum() != SAMPLE_SIZES["test_labeled_positives"]
            or np.intersect1d(xv["event_id"].to_numpy(), xt["event_id"].to_numpy()).size
            or xv["timestamp"].max() >= xt["timestamp"].min()):
        raise ValueError("Archived split counts or chronological separation are invalid")

    xvalid, tvalid = xv["anomaly_score"].to_numpy(), tv["anomaly_score"].to_numpy()
    validation_arms = (xvalid, tvalid, fixed_fusion(xvalid, tvalid, xvalid, tvalid))
    target = BUDGET * xv.height // 1_000_000
    # Freeze every threshold before evaluating test outcomes or constructing test predictions.
    thresholds = [choose_threshold(values, target) for values in validation_arms]

    xtest, ttest = xt["anomaly_score"].to_numpy(), tt["anomaly_score"].to_numpy()
    test_arms = (xtest, ttest, fixed_fusion(xvalid, tvalid, xtest, ttest))
    labels = xt["label"].to_numpy()
    names = (
        (xgb_id, "XGBoost (supervised)"), (tgn_id, "Base TGN"),
        ("fixed_xgb_tgn-s42", "Fixed 50:50 XGBoost + TGN"),
    )
    rows = []
    for (arm, name), test_scores, rule in zip(names, test_arms, thresholds, strict=True):
        threshold, semantics, count = rule
        row = {
            "id": arm, "label": name, "seed": 42,
            **evaluate(labels, test_scores, threshold, semantics),
            "threshold": threshold, "threshold_semantics": semantics,
            "validation_alerts": count,
            "validation_alerts_per_million": count * 1_000_000 / xv.height,
        }
        rows.append(row)

    for row, manifest, audited, original in zip(
        rows[:2], (xgb_manifest, tgn_manifest), (xgb_audit, tgn_audit), (xt, tt), strict=True,
    ):
        audit_checks = {"average_precision": "average_precision", "precision": "precision",
                        "recall": "recall", "f1": "f1", "true_alerts": "tp", "false_alerts": "fp",
                        "false_alerts_per_million": "false_alerts_per_million"}
        original_scores = original["anomaly_score"].to_numpy()
        flags = _alert(original_scores, row["threshold"], row["threshold_semantics"])
        if (any(not math.isclose(row[field], audited[key], rel_tol=1e-12, abs_tol=1e-12)
                for field, key in audit_checks.items())
                or row["threshold"] != manifest["threshold"]
                or row["threshold_semantics"] != manifest["threshold_semantics"]
                or row["validation_alerts"] != manifest["achieved_validation_alert_count"]
                or not np.array_equal(original["is_alert"].to_numpy(), flags)):
            raise ValueError(f"Recomputed constituent disagrees with audited metrics: {row['id']}")

    output.mkdir(parents=True, exist_ok=True)
    filenames = ("comparison.csv", "summary.json", "test_predictions.parquet", "SHA256SUMS")
    output_files = [output / filename for filename in filenames]
    if any(path.exists() for path in output_files):
        raise FileExistsError("Preserve existing outputs; supply a fresh --output folder")
    csv_path, summary_path, prediction_path, hashes_path = output_files
    with csv_path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    predictions = xt.select(KEYS).with_columns(*[
        pl.Series(col, array) for col, array in zip(
            ("xgboost_score", "tgn_score", "fixed_hybrid_score"), test_arms, strict=True,
        )
    ])
    predictions.write_parquet(prediction_path)
    summary = {
        "schema": "fixed_xgb_tgn/v1",
        "scope": "Single-seed retrospective enriched LANL flow benchmark",
        "rows": rows, "sample_sizes": SAMPLE_SIZES,
        "validation_alert_target_per_million": BUDGET,
        "provenance": {
            "archive_path": ARCHIVE.as_posix(), "archive_sha256": ARCHIVE_SHA,
            "audit_path": AUDIT.as_posix(), "audit_sha256": AUDIT_SHA,
            "plan_sha256": PLAN_SHA, "implementation_sha256": _sha(Path(__file__)),
            "dataset_hash": DATASET_SHA, "complete_and_input_member_hashes": hashes,
            "eligibility": "Pinned source, completion IDs and artifact members validated; exact "
                           "chronological validation/test ID, time and label alignment confirmed.",
            "constituent_metrics_verified_against_audit": True,
            "numpy": np.__version__, "polars": pl.__version__, "scikit_learn": sklearn.__version__,
            "predictions_sha256": _sha(prediction_path), "comparison_csv_sha256": _sha(csv_path),
        },
        "caveats": [
            "Fixed 50:50 mean of each model's right-continuous validation ECDF percentiles.",
            "No new training. XGBoost uses supervised information and so does the hybrid.",
            "The same retrospective test events are used for all three arms; not independent.",
            "Average precision is threshold-free. Other metrics use each validation-frozen rule.",
            "False alerts are unmatched to the available labels, not known benign events.",
        ],
    }
    with summary_path.open("x", encoding="utf-8") as file:
        json.dump(summary, file, indent=2, allow_nan=False)
        file.write("\n")
    with hashes_path.open("x", encoding="ascii") as file:
        for path in (PLAN, Path(__file__), HERE / "test_fixed_fusion.py",
                     csv_path, summary_path, prediction_path):
            file.write(f"{_sha(path)}  {path.name}\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=HERE.parents[1])
    parser.add_argument("--output", type=Path, default=HERE)
    arguments = parser.parse_args()
    print(json.dumps(run(arguments.root, arguments.output)["rows"], indent=2))


if __name__ == "__main__":
    main()
