"""Export exact frozen serving inputs from a completed run on approved cloud only."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import polars as pl

from cloud.phase2.identity import source_identity
from cloud.phase2.verify_bundle import verify_training_parity
from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget
from latmove_tgn.features.causal_features import FEATURE_NAMES
from latmove_tgn.streaming.bundle import BundleManifest, InferenceBundle
from latmove_tgn.training.cloud_guard import require_cloud


def export_bundle(run: Path, dataset: Path, output: Path, warm_up_events: int):
    require_cloud()
    if output.exists():
        raise ValueError("export destination must be new")
    manifest = json.loads((run / "manifest.json").read_text())
    marker = json.loads((run / "complete.json").read_text())
    for name in ("manifest.json", "checkpoint/model.pt", "validation_scores.parquet"):
        if hashlib.sha256((run / name).read_bytes()).hexdigest() != marker["artifact_hashes"][name]:
            raise ValueError(f"artifact hash mismatch: {name}")
    protocol = manifest["protocol"]
    prepared = json.loads((dataset / "manifest.json").read_text())
    if prepared["dataset_hash"] != manifest["dataset_hash"]:
        raise ValueError("run/prepared dataset identity mismatch")
    if protocol["feature_columns"] != ["feature_" + name for name in FEATURE_NAMES]:
        raise ValueError("only authentication feature schema is supported")
    saved_validation = pl.read_parquet(run / "validation_scores.parquet", columns=["anomaly_score"])
    threshold_rule = select_threshold_for_alert_budget(
        saved_validation["anomaly_score"].to_numpy(),
        manifest["configured_alert_budget_per_million"])
    if (threshold_rule.threshold != manifest["threshold"]
            or threshold_rule.threshold_semantics != manifest["threshold_semantics"]):
        raise ValueError("recorded threshold does not match the saved validation decision rule")
    # Reconstruct exact categorical mappings from saved training rows, rather than
    # guessing category names or fitting a different vocabulary to live records.
    frame = pl.read_parquet(dataset / "train.parquet", columns=[
        "authentication_type", "logon_type",
        "feature_authentication_type_id", "feature_logon_type_id"])
    vocabularies = {}
    for name in ("authentication_type", "logon_type"):
        index = FEATURE_NAMES.index(name + "_id")
        pairs = frame.select(name, "feature_" + name + "_id").unique().iter_rows()
        vocabulary = {}
        for category, value in pairs:
            if protocol.get("already_scaled"):
                value = value * protocol["feature_std"][index] + protocol["feature_mean"][index]
            integer = round(value)
            if abs(value - integer) > 1e-6 or integer <= 0:
                raise ValueError("saved categorical feature does not reconstruct an integer ID")
            if category in vocabulary and vocabulary[category] != integer:
                raise ValueError("inconsistent saved categorical mapping")
            vocabulary[category] = integer
        vocabularies[name + "s"] = vocabulary
    bundle = BundleManifest(
        model_name=manifest["model_name"],
        weights_sha256=marker["artifact_hashes"]["checkpoint/model.pt"],
        feature_names=list(FEATURE_NAMES), feature_mean=protocol["feature_mean"],
        feature_std=protocol["feature_std"], **vocabularies,
        threshold=manifest["threshold"], threshold_semantics=manifest["threshold_semantics"],
        threshold_provenance=(
            f"validation rule from manifest sha256:{marker['artifact_hashes']['manifest.json']}"),
        training_provenance=(
            f"{manifest['run_id']}; dataset:{manifest['dataset_hash']}; provenance audit required"),
        warm_up_events=warm_up_events)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bundle-export-", dir=output.parent) as temporary:
        staged = Path(temporary) / "bundle"
        staged.mkdir()
        shutil.copyfile(run / "checkpoint/model.pt", staged / "model.pt")
        (staged / "bundle.json").write_text(bundle.model_dump_json(indent=2), encoding="utf-8")
        loaded = InferenceBundle(staged)
        parity = verify_training_parity(staged, dataset,
                                        already_scaled=bool(protocol.get("already_scaled")))
        receipt = {
            "bundle_hash": loaded.bundle_hash, "weights_sha256": bundle.weights_sha256,
            "vocabulary_source": "saved training categorical features",
            "warm_up_events": warm_up_events, "training_parity": parity,
            "validation_scores_sha256": marker["artifact_hashes"]["validation_scores.parquet"],
            "prepared_manifest_sha256": hashlib.sha256(
                (dataset / "manifest.json").read_bytes()).hexdigest(),
            "export_source": source_identity(Path(__file__).resolve().parents[2]),
            "status": "verified engineering export; deployment selection and efficacy pending"}
        (staged / "export-receipt.json").write_text(json.dumps(receipt, indent=2))
        staged.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--warm-up-events", type=int, required=True)
    args = parser.parse_args()
    export_bundle(args.run, args.dataset, args.output, args.warm_up_events)
