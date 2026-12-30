"""Fit/evaluate a fixed logistic arm on the exact November seed-42 LANL rows."""

import argparse
import csv
import hashlib
import io
import json
import os
import platform
import warnings
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl
import scipy
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
INPUT = Path("artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin")
SNAPSHOT = Path("artifacts/portable/flow-controls-s42-slice03-output-v1/latmove-output") / (
    "snapshot-1795509142957390585-c0960f36accd.bin"
)
INPUT_SHA = "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08"
SNAPSHOT_SHA = "c0960f36accd214ff0df33b3c42d37fcaeb500b5392528e222dc365c79e5a86b"
DATASET_SHA = "57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f"
SOURCE_SHA = "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489"
PROTOCOL_SHA = "1a079789f12028c8ab041cffc721da2d3f2328638ec85df75c94cd60b2497861"
XGB_COMPLETE_SHA = "6fd3af7234a240d4efeb832886dd29d0fcd1639635f9ee894eef3744ec4dfd9f"
XGB_PREFIX = "evidence/results/lanl-flow/runs/xgboost_supervised-s42/"
SOURCE_FILES = (
    "cloud/star_v3/run_matrix.py", "src/latmove_tgn/models/feature_models.py",
    "src/latmove_tgn/features/scaling.py", "src/latmove_tgn/evaluation/evaluator.py",
    "src/latmove_tgn/evaluation/thresholds.py",
)
COUNTS = {"train": (100_598, 598), "validation": (100_052, 52), "test": (250_050, 50)}
KEYS = ("event_id", "timestamp", "label")
BUDGET = 1_000
SEED = 42
FILES = ("validation_predictions.parquet", "test_predictions.parquet", "comparison.csv",
         "summary.json", "SHA256SUMS")


def sha_file(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verified_member(archive, member, expected):
    data = archive.read(member)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Archive member hash mismatch: {member}")
    return data


def training_statistics(matrix, columns):
    mean = matrix.mean(axis=0)
    std = matrix.std(axis=0)
    std = np.where(std < 1e-9, 1.0, std)
    indicators = ["available" in name or "matched" in name for name in columns]
    mean[indicators], std[indicators] = 0.0, 1.0
    return mean, std


def apply_rule(scores, threshold, semantics):
    if semantics == "inclusive":
        return scores >= threshold
    if semantics == "strict":
        return scores > threshold
    raise ValueError(f"Unexpected threshold semantics: {semantics}")


def validate_scores(scores):
    if (scores.ndim != 1 or not scores.size or not np.isfinite(scores).all()
            or np.any((scores < 0) | (scores > 1))):
        raise ValueError("Scores must be a nonempty finite vector in [0, 1]")


def validation_rule(scores, budget):
    validate_scores(scores)
    if not 1 <= budget <= 1_000_000:
        raise ValueError("Alert budget out of range")
    target = len(scores) * budget // 1_000_000
    if target == 0:
        return 1.0, "strict", 0
    threshold = float(np.sort(scores)[-target])
    inclusive = int(np.count_nonzero(scores >= threshold))
    if inclusive <= target:
        return threshold, "inclusive", inclusive
    return threshold, "strict", int(np.count_nonzero(scores > threshold))


def event_metrics(labels, scores, threshold, semantics):
    flags = apply_rule(scores, threshold, semantics)
    truth = labels == 1
    positives = int(truth.sum())
    tp = int(np.count_nonzero(truth & flags))
    fp = int(np.count_nonzero(~truth & flags))
    return {
        "average_precision": float(average_precision_score(labels, scores)),
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / positives,
        "f1": 2 * tp / (tp + fp + positives),
        "true_alerts": tp,
        "false_alerts": fp,
        "missed_labeled_positives": positives - tp,
        "false_alerts_per_million": fp * 1_000_000 / (len(labels) - positives),
        "test_alerts_per_million": (tp + fp) * 1_000_000 / len(labels),
    }


def require_alignment(frame, reference, columns):
    if not frame.select(columns).equals(reference.select(columns)):
        raise ValueError("Event alignment with archived XGBoost predictions failed")


def read_partition(archive, split, digests, columns, limits):
    name = f"dataset/{split}.parquet"
    fields = (*KEYS, "source_host", "destination_host", *columns)
    frame = pl.read_parquet(io.BytesIO(verified_member(archive, name, digests[name])),
                            columns=list(fields)).sort("timestamp", "event_id")
    frame = frame.rename({"source_host": "source", "destination_host": "destination"})
    start, end = limits
    count, positives = COUNTS[split]
    if (frame.height != count or frame["event_id"].n_unique() != count
            or any(frame.null_count().row(0)) or set(frame["label"].unique()) != {0, 1}
            or frame["label"].sum() != positives or frame["timestamp"].min() < start
            or frame["timestamp"].max() >= end):
        raise ValueError(f"Unexpected {split} cohort or chronological boundaries")
    matrix = frame.select(columns).to_numpy()
    if not np.isfinite(matrix).all():
        raise ValueError(f"Nonfinite causal feature in {split}")
    return frame, matrix


def predict(model, matrix, mean, std):
    with threadpool_limits(limits=1, user_api="blas"):
        scores = model.predict_proba((matrix - mean) / std)[:, 1]
    validate_scores(scores)
    return scores


def prediction_frame(frame, scores, threshold, semantics):
    return frame.select(*KEYS, "source", "destination").with_columns(
        pl.Series("anomaly_score", scores), pl.Series("is_alert", apply_rule(scores, threshold, semantics))
    )


def run(input_path, snapshot_path, output, protocol_path=None, provider="external"):
    if any((output / name).exists() for name in FILES):
        raise FileExistsError("Preserve existing results; pass a fresh output directory")
    if (sha_file(input_path), sha_file(snapshot_path)) != (INPUT_SHA, SNAPSHOT_SHA):
        raise ValueError("Pinned portable input or archived XGBoost snapshot changed")
    protocol_path = protocol_path or HERE / "PROTOCOL.md"
    if sha_file(protocol_path) != PROTOCOL_SHA:
        raise ValueError("Fixed logistic protocol has changed")

    with ZipFile(input_path) as inputs, ZipFile(snapshot_path) as snapshot:
        if any(len(set(z.namelist())) != len(z.namelist()) for z in (inputs, snapshot)):
            raise ValueError("Duplicate ZIP member is ambiguous")
        input_manifest = json.loads(inputs.read("manifest.json"))
        snapshot_identity = json.loads(snapshot.read("manifest.json"))["identity"]
        if (input_manifest["dataset_hash"] != DATASET_SHA or snapshot_identity["dataset_hash"] != DATASET_SHA
                or snapshot_identity["input_sha256"] != INPUT_SHA
                or snapshot_identity["training_source_sha256"] != SOURCE_SHA):
            raise ValueError("Prepared dataset and XGBoost snapshot do not share the archived identity")
        all_input_digests = {name: item["sha256"] for name, item in input_manifest["files"].items()}
        input_digests = {name: digest for name, digest in all_input_digests.items()
                         if name.startswith("dataset/") or name == "training-source.zip"}
        source = verified_member(inputs, "training-source.zip", SOURCE_SHA)
        with ZipFile(io.BytesIO(source)) as original:
            source_digests = {name: hashlib.sha256(original.read(name)).hexdigest() for name in SOURCE_FILES}

        complete = json.loads(verified_member(snapshot, XGB_PREFIX + "complete.json", XGB_COMPLETE_SHA))
        xgb_digests = {name: complete["artifact_hashes"][name] for name in (
            "manifest.json", "validation_scores.parquet", "scores.parquet"
        )}
        xgb = json.loads(verified_member(snapshot, XGB_PREFIX + "manifest.json", xgb_digests["manifest.json"]))
        if (complete["model"] != "xgboost_supervised" or complete["seed"] != SEED
                or xgb["run_id"] != "xgboost_supervised-s42" or xgb["seed"] != SEED
                or xgb["dataset_hash"] != DATASET_SHA or xgb["metrics"] != complete["metrics"]
                or xgb["configured_alert_budget_per_million"] != BUDGET):
            raise ValueError("Archived XGBoost comparator does not match the designated run")
        manifest = json.loads(verified_member(inputs, "dataset/manifest.json", input_digests["dataset/manifest.json"]))
        if manifest["dataset_hash"] != DATASET_SHA or manifest.get("already_scaled"):
            raise ValueError("Expected the unscaled November flow data")
        columns = tuple(manifest["feature_columns"])
        if (len(columns) != 33 or len(set(columns)) != 33 or not all(c.startswith("feature_") for c in columns)
                or columns != tuple(xgb["protocol"]["feature_columns"])):
            raise ValueError("Feature set does not match the archived XGBoost comparator")
        bounds = manifest["protocol"]
        limits = {"train": (0, bounds["train_end"]), "validation": (bounds["train_end"], bounds["validation_end"]),
                  "test": (bounds["validation_end"], bounds["end_time"])}

        train, train_matrix = read_partition(inputs, "train", input_digests, columns, limits["train"])
        mean, std = training_statistics(train_matrix, columns)
        # Compare float64 results with the saved train-only stats; permit rounding across platforms.
        for actual, key in ((mean, "feature_mean"), (std, "feature_std")):
            np.testing.assert_allclose(actual, xgb["protocol"][key], rtol=1e-12, atol=1e-12)
        model = LogisticRegression(C=1.0, solver="lbfgs", fit_intercept=True, class_weight=None,
                                   random_state=SEED, tol=1e-8, max_iter=2_000)
        with threadpool_limits(limits=1, user_api="blas"), warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            model.fit((train_matrix - mean) / std, train["label"].to_numpy())
        if not np.array_equal(model.classes_, [0, 1]):
            raise ValueError("Unexpected positive-class probability column")

        validation, val_matrix = read_partition(inputs, "validation", input_digests, columns, limits["validation"])
        validation_scores = predict(model, val_matrix, mean, std)
        threshold, semantics, count = validation_rule(validation_scores, BUDGET)
        xgb_val = pl.read_parquet(io.BytesIO(verified_member(snapshot, XGB_PREFIX + "validation_scores.parquet",
                                                            xgb_digests["validation_scores.parquet"])))
        require_alignment(validation, xgb_val, KEYS)
        xgb_rule = validation_rule(xgb_val["anomaly_score"].to_numpy(), BUDGET)
        if xgb_rule != (xgb["threshold"], xgb["threshold_semantics"], xgb["achieved_validation_alert_count"]):
            raise ValueError("Threshold code did not reproduce the archived XGBoost rule")

        # Open test features and labels only after the model, scaling and threshold are fixed.
        test, test_matrix = read_partition(inputs, "test", input_digests, columns, limits["test"])
        for earlier, later in ((train, validation), (train, test), (validation, test)):
            if np.intersect1d(earlier["event_id"].to_numpy(), later["event_id"].to_numpy()).size:
                raise ValueError("Train, validation and test IDs must be disjoint")
        xgb_test = pl.read_parquet(io.BytesIO(verified_member(snapshot, XGB_PREFIX + "scores.parquet",
                                                             xgb_digests["scores.parquet"])))
        require_alignment(test, xgb_test, (*KEYS, "source", "destination"))
        test_scores = predict(model, test_matrix, mean, std)

    row = {
        "id": "logistic_supervised-s42", "label": "Logistic regression (supervised, 33 features)", "seed": SEED,
        **event_metrics(test["label"].to_numpy(), test_scores, threshold, semantics),
        "threshold": threshold, "threshold_semantics": semantics, "validation_alerts": count,
        "validation_alerts_per_million": count * 1_000_000 / validation.height,
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, frame, scores in zip(FILES[:2], (validation, test), (validation_scores, test_scores), strict=True):
        with (output / name).open("xb") as file:
            prediction_frame(frame, scores, threshold, semantics).write_parquet(file)
    with (output / "comparison.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)

    summary = {
        "schema": "logistic_lanl_detection/v1",
        "scope": "Single-seed retrospective enriched LANL flow benchmark; event detection",
        "row": row,
        "sample_sizes": {split: {"events": n, "labeled_positives": p, "negative_labeled_events": n - p}
                         for split, (n, p) in COUNTS.items()},
        "validation_alert_target_per_million": BUDGET,
        "validation_target_alert_count": validation.height * BUDGET // 1_000_000,
        "fit": {
            "training_rows": "Exactly the archived prepared training partition, no re-thinning or weighting",
            "features": list(columns), "flow_policy": manifest["flow_policy"],
            "standardization": "Archived train-only population moments; preserve availability/matched indicators",
            "mean": mean.tolist(), "std": std.tolist(),
            "configuration": {"penalty": "L2", "C": 1.0, "solver": "lbfgs", "class_weight": None,
                              "fit_intercept": True, "tol": 1e-8, "max_iter": 2_000, "blas_threads": 1},
            "iterations": int(model.n_iter_[0]), "coef": model.coef_[0].tolist(),
            "intercept": float(model.intercept_[0]),
        },
        "provenance": {
            "provider": provider, "input_path": str(input_path), "input_sha256": INPUT_SHA,
            "snapshot_path": str(snapshot_path), "snapshot_sha256": SNAPSHOT_SHA,
            "training_source_sha256": SOURCE_SHA, "dataset_hash": DATASET_SHA,
            "input_member_hashes": input_digests, "original_source_member_hashes": source_digests,
            "xgboost_member_hashes": {"complete.json": XGB_COMPLETE_SHA, **xgb_digests},
            "fixed_protocol_sha256": PROTOCOL_SHA, "implementation_sha256": sha_file(Path(__file__)),
            "alignment": "Exact archived XGBoost validation/test ID, timestamp and label; test endpoints match",
            "archived_threshold_rule_reproduced": True,
            "python": platform.python_version(), "system": platform.system(),
            "numpy": np.__version__, "scipy": scipy.__version__, "polars": pl.__version__,
            "scikit_learn": sklearn.__version__,
            "output_sha256": {name: sha_file(output / name) for name in FILES[:3]},
        },
        "caveats": [
            "The test cohort was previously examined; no independent prospective claim.",
            "Known positives are retained and negative-labeled rows are min-hash sampled by partition.",
            "False alerts are unmatched to available red-team labels, not verified benign events.",
            "The evaluation is event-level, not attack-path reconstruction or KEV-proxy scoring.",
        ],
    }
    with (output / "summary.json").open("x", encoding="utf-8") as file:
        file.write(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    with (output / "SHA256SUMS").open("x", encoding="ascii") as file:
        for name in FILES[:-1]:
            file.write(f"{sha_file(output / name)}  {name}\n")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=HERE.parents[1] / INPUT)
    parser.add_argument("--snapshot", type=Path, default=HERE.parents[1] / SNAPSHOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, default=HERE / "PROTOCOL.md")
    args = parser.parse_args()
    provider = "kaggle/private-cpu" if os.environ.get("KAGGLE_KERNEL_RUN_TYPE") else "external"
    print(json.dumps(run(args.input, args.snapshot, args.output, args.protocol, provider)["row"], indent=2))


if __name__ == "__main__":
    main()
