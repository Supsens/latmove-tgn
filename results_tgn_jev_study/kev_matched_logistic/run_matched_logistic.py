"""Reproduce the original Kev-pilot logistic control on the matched LANL split."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import polars as pl
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = Path("artifacts/portable/flow-20261115-v4/dataset/portable-flow-inputs.bin")
ONLINE_ARCHIVE = Path("artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin")
ARCHIVE_SHA = {
    ARCHIVE: "087e1f3f90c11afffa4fa0de642ee12db3ae60ef19d1067a17357e0eb4dbbfac",
    ONLINE_ARCHIVE: "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08",
}
PILOT = Path("results_tgn_jev_study/kev_label_proxy")
FIXED_TEST = Path("results_tgn_jev_study/xgb_tgn_fixed/test_predictions.parquet")
ORIGINAL_RECIPE = Path("scripts/prepare_kev_label_pilot.py")
INPUT_SHA = {
    PILOT / "receipt.json": "22e4dbdaa95bc0e4dc14bece352367f467f8b6e1bdd5db10fe659ec977f87078",
    FIXED_TEST: "e229e250972636d027e1d03b74cf0df902f155ec788fc94ffb71e8fac5799490",
}
MEMBER_SHA = {
    "manifest.json": "5fd3c66b9b48618a931f7c08803f12cfebf023a3a22cca0e707a5c4dc3b57ae1",
    "train.parquet": "c91ef36b9c0f95b6c3bf572ade49680b128c795da72fa617f266092c321d4c88",
    "validation.parquet": "5d43aeb0c0d662801f90f0c47612faae3b0a638e30a2225cd7d893078354df7c",
    "test.parquet": "644cf132276de2179da515ea50f0e4dd4cae530d8cc042c76aec47878ad88132",
}
DATASET_HASH = "57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f"
KEYS = ("event_id", "timestamp", "label")
FEATURES = tuple("feature_" + name for name in (
    "pair_count", "source_recency", "destination_recency", "source_fan_out",
    "destination_fan_in", "source_failure_rate", "authentication_type_id",
    "logon_type_id", "self_loop", "current_failure", "pair_recency",
))
SCHEMA = {**dict.fromkeys(KEYS, pl.Int64), **dict.fromkeys(FEATURES, pl.Float64)}
SCORE = "logistic_matched_score"
TOLERANCE = 1e-10
BUDGET = 1_000
FILES = ("validation_predictions.parquet", "test_predictions.parquet", "summary.json", "SHA256SUMS")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_member(archive, name):
    data = archive.read(f"dataset/{name}")
    if hashlib.sha256(data).hexdigest() != MEMBER_SHA[name]:
        raise ValueError(f"Unexpected archive member: {name}")
    return data


def validate_rows(frame, expected_count, expected_positives):
    if (frame.height != expected_count or frame["event_id"].n_unique() != expected_count
            or not frame["timestamp"].is_sorted() or sum(frame.null_count().row(0))
            or set(frame["label"].unique()) != {0, 1}
            or frame["label"].sum() != expected_positives
            or not np.isfinite(frame.select(FEATURES).to_numpy()).all()):
        raise ValueError("Unexpected row identity, ordering, class counts, or feature values")


def read_pilot_requests(path, expected_rows):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        data = json.loads(line)
        label = data["questions"]["published_annotation"]["label"]
        if type(label) is not bool or set(data["state"]) != {c[8:] for c in FEATURES}:
            raise ValueError(f"Malformed typed request: {path.name}")
        rows.append({
            "event_id": int(data["_meta"]["id"]),
            "timestamp": int(data["_meta"]["group_id"]),
            "label": int(label),
            **{name: float(data["state"][name[8:]]) for name in FEATURES},
        })
    frame = pl.DataFrame(rows, schema=SCHEMA)
    validate_rows(frame, expected_rows, expected_rows // 2)
    if not frame.equals(frame.sort("timestamp", "event_id")):
        raise ValueError("The original fit and validation samples must keep their published order")
    return frame


def verify_pilot_membership(pilot, archived):
    aligned = pilot.select("event_id").join(archived, on="event_id", maintain_order="left")
    if not pilot.equals(aligned.select(*KEYS, *FEATURES)):
        raise ValueError("Pilot keys or covariates disagree with the designated archived split")


def verify_prior_split(earlier, later):
    if (earlier["timestamp"].max() >= later["timestamp"].min()
            or np.intersect1d(earlier["event_id"].to_numpy(), later["event_id"].to_numpy()).size):
        raise ValueError("Partitions must have disjoint event IDs and strictly increasing timestamps")


def read_partition(archive, name, count, positives):
    frame = pl.read_parquet(io.BytesIO(load_member(archive, f"{name}.parquet")), columns=list(SCHEMA))
    validate_rows(frame, count, positives)
    return frame


def predict(model, frame):
    scores = model.predict_proba(frame.select(FEATURES).to_numpy())[:, 1]
    if not np.isfinite(scores).all() or np.any(scores < 0.0) or np.any(scores > 1.0):
        raise ValueError("Invalid logistic scores")
    return scores


def freeze_threshold(scores):
    target = BUDGET * len(scores) // 1_000_000
    cutoff = float(np.sort(scores)[-target])
    inclusive = int(np.count_nonzero(scores >= cutoff))
    if inclusive <= target:
        return cutoff, "inclusive", inclusive
    return cutoff, "strict", int(np.count_nonzero(scores > cutoff))


def summarize(labels, scores, threshold, semantics, count):
    flags = scores >= threshold if semantics == "inclusive" else scores > threshold
    gold = labels == 1
    tp = int(np.count_nonzero(gold & flags))
    fp = int(np.count_nonzero(~gold & flags))
    positives = int(gold.sum())
    return {
        "average_precision": float(average_precision_score(gold, scores)),
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / positives,
        "f1": (2 * tp) / (tp + fp + positives),
        "true_alerts": tp,
        "false_alerts": fp,
        "false_alerts_per_million": fp * 1_000_000 / (len(gold) - positives),
        "test_alerts_per_million": (tp + fp) * 1_000_000 / len(gold),
        "threshold": threshold,
        "threshold_semantics": semantics,
        "validation_alerts": count,
        "validation_alerts_per_million": count * 1_000_000 / 100_052,
    }


def run(root, output, archive_path=ARCHIVE):
    if any((output / basename).exists() for basename in FILES):
        raise FileExistsError("Preserve existing outputs; supply a fresh --output folder")

    expected_input_sha = {**INPUT_SHA, archive_path: ARCHIVE_SHA[archive_path]}
    inputs = {path.as_posix(): digest(root / path) for path in expected_input_sha}
    if inputs != {path.as_posix(): value for path, value in expected_input_sha.items()}:
        raise ValueError("Pinned archive, pilot receipt, or fixed-test hash mismatch")
    prior = json.loads((root / PILOT / "receipt.json").read_text(encoding="utf-8"))
    for name, expected in prior["sha256"].items():
        relative = PILOT / name
        inputs[relative.as_posix()] = digest(root / relative)
        if inputs[relative.as_posix()] != expected:
            raise ValueError(f"Pinned pilot input mismatch: {name}")

    pilot_train = read_pilot_requests(root / PILOT / "train.jsonl", 256)
    pilot_validation = read_pilot_requests(root / PILOT / "validation.jsonl", 104)
    verify_prior_split(pilot_train, pilot_validation)

    with ZipFile(root / archive_path) as archive:
        members = archive.namelist()
        if len(members) != len(set(members)):
            raise ValueError("Ambiguous duplicate archive members")
        manifest = json.loads(load_member(archive, "manifest.json"))
        if (manifest["dataset_hash"] != DATASET_HASH
                or manifest["feature_columns"][:len(FEATURES)] != list(FEATURES)):
            raise ValueError("Wrong archived feature set or study identity")
        train = read_partition(archive, "train", 100_598, 598)
        validation = read_partition(archive, "validation", 100_052, 52)
        verify_prior_split(train, validation)
        verify_pilot_membership(pilot_train, train)
        verify_pilot_membership(pilot_validation, validation)

        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
        model.fit(pilot_train.select(FEATURES).to_numpy(), pilot_train["label"].to_numpy())
        reproduced = predict(model, pilot_validation)
        original = pl.read_parquet(root / PILOT / "logistic_validation.parquet")
        if not original.select(KEYS).equals(pilot_validation.select(KEYS)):
            raise ValueError("Published logistic predictions and pilot validation rows do not align")
        max_error = float(np.max(np.abs(original["logistic_proxy_score"].to_numpy() - reproduced)))
        prior_ap = float(average_precision_score(pilot_validation["label"].to_numpy(), reproduced))
        if not max_error <= TOLERANCE or abs(prior_ap - prior["logistic_validation_ap"]) > 1e-12:
            raise ValueError(f"Original 104 pilot predictions did not reproduce; max error {max_error}")

        validation_scores = predict(model, validation)
        threshold = freeze_threshold(validation_scores)

        # Only open and score the test partition after all fitting and the alert rule are frozen.
        test = read_partition(archive, "test", 250_050, 50)
        verify_prior_split(train, test)
        verify_prior_split(validation, test)
        fixed_test = pl.read_parquet(root / FIXED_TEST, columns=list(KEYS))
        if not test.select(KEYS).equals(fixed_test):
            raise ValueError("Test rows do not exactly align with fixed XGBoost/TGN")
        test_scores = predict(model, test)

    output.mkdir(parents=True, exist_ok=True)
    artifact_hashes = {}
    for name, frame, scores in zip(FILES[:2], (validation, test), (validation_scores, test_scores), strict=True):
        path = output / name
        with path.open("xb") as file:
            frame.select(KEYS).with_columns(pl.Series(SCORE, scores)).write_parquet(file)
        artifact_hashes[name] = digest(path)

    receipt = {
        "schema": "kev_matched_logistic/v1",
        "scope": "Matched-information control on a previously examined retrospective LANL flow benchmark",
        "label_zero": "Unmatched to published annotations; actual attack status unknown",
        "sample_sizes": {
            "pilot_training_events": pilot_train.height, "pilot_training_positives": pilot_train["label"].sum(),
            "pilot_validation_events": pilot_validation.height,
            "pilot_validation_positives": pilot_validation["label"].sum(),
            "validation_events": validation.height, "validation_positives": validation["label"].sum(),
            "test_events": test.height, "test_positives": test["label"].sum(),
        },
        "fit": {
            "source": ORIGINAL_RECIPE.as_posix(),
            "source_sha256": digest(root / ORIGINAL_RECIPE),
            "features": list(FEATURES),
            "recipe": "StandardScaler() + LogisticRegression(max_iter=1000, random_state=42); sklearn defaults otherwise",
            "fit_rows": "Original 256 balanced pilot training requests in archived order; no refit on validation",
        },
        "original_pilot_validation": {
            "max_absolute_score_delta": max_error, "absolute_tolerance": TOLERANCE,
            "average_precision": prior_ap,
        },
        "validation_alert_target_per_million": BUDGET,
        "result": summarize(test["label"].to_numpy(), test_scores, *threshold),
        "provenance": {
            "dataset_hash": DATASET_HASH,
            "input_sha256": inputs,
            "archive_member_sha256": {f"dataset/{k}": v for k, v in MEMBER_SHA.items()},
            "code_sha256": digest(Path(__file__)),
            "artifact_sha256": artifact_hashes.copy(),
            "alignment": "Pilot split rows match archived keys and all 11 inputs; test keys exactly match fixed scores in order.",
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "polars": pl.__version__,
        },
    }
    path = output / "summary.json"
    with path.open("x", encoding="utf-8") as file:
        file.write(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    artifact_hashes[path.name] = digest(path)
    with (output / "SHA256SUMS").open("x", encoding="ascii") as file:
        for name, hash_value in artifact_hashes.items():
            file.write(f"{hash_value}  {name}\n")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--online-v3", action="store_true",
                        help="Use the separately pinned Kaggle v3 container; same four dataset members")
    args = parser.parse_args()
    archive_path = ONLINE_ARCHIVE if args.online_v3 else ARCHIVE
    print(json.dumps(run(args.root, args.output, archive_path)["result"], indent=2, allow_nan=False))
