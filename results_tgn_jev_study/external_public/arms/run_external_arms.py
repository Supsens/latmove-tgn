"""Run genuine LatMove models on a prepared, authentication-only synthetic cohort."""

import argparse
import copy
import hashlib
import json
import platform
import time
import warnings
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import polars as pl

AUTH_FEATURES = tuple("feature_" + name for name in (
    "pair_count", "source_recency", "destination_recency", "source_fan_out", "destination_fan_in",
    "source_failure_rate", "authentication_type_id", "logon_type_id", "self_loop", "current_failure",
    "pair_recency",
))
EVENT_COLUMNS = ("event_id", "timestamp", "source_user", "source_host", "destination_host",
                 "authentication_type", "logon_type", "success", "label")
KEYS = ("event_id", "timestamp", "label")
HYBRIDS = {
    "tgn_gru_mean": {"fusion": "average"}, "star_tgn_hybrid": {},
    "star_tgn_hybrid_no_risk": {"use_risk": False},
    "star_tgn_hybrid_no_path": {"use_path_context": False},
    "star_tgn_hybrid_no_sequence": {"use_sequence": False},
}
TGN_ABLATIONS = {
    "tgn_no_time": {"use_time_encoding": False},
    "tgn_no_memory": {"use_memory": False},
    "tgn_no_edge_features": {"use_edge_features": False},
}
STAGES = {
    "classical": ("logistic", "xgboost_supervised", "rarity", "isolation_forest"),
    "graph": ("static_graphsage", "tgn"),
    "attention": ("gru", "tgn_attn", *HYBRIDS),
    "ablation": tuple(TGN_ABLATIONS),
}
COUNTS = {"train": 71_891, "validation": 18_109, "test": 90_000}
DATASET_SHA = "3920cfe0063eb2eca9b98cf961fb4de72fb8acead0b83d74698b3a18934ca7c0"
PARQUET_SHA = {
    "train.parquet": "bf7c7120565eb570e996a31b02c99c7bf82044161288fb59b05ac223e45cb00d",
    "validation.parquet": "92eae08b6d8bb10b48e97a01de7e81039f6c897f4795a7723b8588e127c0355a",
    "test.parquet": "fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e",
}
SEED = 42
EPOCHS = 3
PATIENCE = 2
BUDGET = 1_000
SOURCE_SHA = "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489"


def sha_file(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def require_feature_order(columns):
    if tuple(columns) != AUTH_FEATURES:
        raise ValueError("Expected exactly the 11 archived authentication feature columns in order")


def read_split(dataset, manifest, split):
    name = f"{split}.parquet"
    path = dataset / name
    digests = manifest["parquet_sha256"]
    if sha_file(path) != PARQUET_SHA[name] or digests.get(name) != PARQUET_SHA[name]:
        raise ValueError(f"Converter output SHA-256 mismatch: {name}")
    frame = pl.read_parquet(path, columns=[*EVENT_COLUMNS, *AUTH_FEATURES])
    if (frame.height != COUNTS[split] or any(frame.null_count().row(0))
            or frame["event_id"].n_unique() != frame.height or set(frame["label"].unique()) != {0, 1}
            or not np.isfinite(frame.select(AUTH_FEATURES).to_numpy()).all()):
        raise ValueError(f"Unexpected identity, class coverage or finite features in {split}")
    return frame.sort("timestamp", "event_id")


def check_separation(earlier, later):
    if (earlier["timestamp"].max() >= later["timestamp"].min()
            or np.intersect1d(earlier["event_id"].to_numpy(), later["event_id"].to_numpy()).size):
        raise ValueError("Chronological partitions overlap in event IDs or time")


def to_batches(frame, mean, std):
    from latmove_tgn.contracts import AuthEvent, EventBatch
    from latmove_tgn.models.base import ModelBatch

    frame = frame.sort("timestamp", "event_id")
    times = frame["timestamp"].to_numpy()
    breaks = [0, *(np.flatnonzero(times[1:] != times[:-1]) + 1), frame.height]
    features = (frame.select(AUTH_FEATURES).to_numpy() - mean) / std
    events = [AuthEvent(*row) for row in frame.select(EVENT_COLUMNS).iter_rows()]
    batches = tuple(ModelBatch(EventBatch(tuple(events[start:end])), features[start:end])
                    for start, end in zip(breaks, breaks[1:]) if end > start)
    return frame, batches


def matrix(batches):
    return np.concatenate([batch.features for batch in batches], axis=0)


def labels(batches):
    return np.asarray([event.label for batch in batches for event in batch.events.events], dtype=np.int64)


def unlabel(batch):
    from latmove_tgn.contracts import EventBatch
    from latmove_tgn.models.base import ModelBatch

    return ModelBatch(EventBatch(tuple(replace(event, label=0) for event in batch.events.events)),
                      batch.features)


def prime(model, train):
    if hasattr(model, "reset_state"):
        model.reset_state()
    if not hasattr(model, "score_many") and hasattr(model, "observe"):
        for batch in train:
            model.observe(unlabel(batch))


def score(model, batches):
    if hasattr(model, "predict_proba"):
        return model.predict_proba(matrix(batches))[:, 1]
    if getattr(model, "model_name", None) == "xgboost_scenario":
        return model.estimator.predict_proba(matrix(batches))[:, 1]
    if getattr(model, "model_name", None) == "isolation_forest":
        raw = model._raw_anomaly(matrix(batches))
        return np.searchsorted(model.calibration, raw, side="right") / len(model.calibration)
    clean = tuple(unlabel(batch) for batch in batches)
    if hasattr(model, "score_many"):
        return model.score_many(clean)
    pieces = []
    for batch in clean:
        pieces.append(model.score_before_observe(batch))
        model.observe(batch)
    return np.concatenate(pieces)


def fit_arm(name, train, validation, work, experts):
    from latmove_tgn.training.cloud_guard import require_cloud

    require_cloud()
    if name == "logistic":
        from sklearn.exceptions import ConvergenceWarning
        from sklearn.linear_model import LogisticRegression

        config = {"C": 1.0, "solver": "lbfgs", "max_iter": 2000, "tol": 1e-8, "class_weight": None}
        model = LogisticRegression(random_state=SEED, **config)
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            model.fit(matrix(train), labels(train))
        return model, {**config, "penalty": "L2"}, "supervised"
    if name == "xgboost_supervised":
        from latmove_tgn.models.feature_models import XGBoostScenarioScorer

        config = {"n_estimators": 200, "max_depth": 4, "learning_rate": .1}
        model = XGBoostScenarioScorer(SEED, **config)
        model.estimator.set_params(n_jobs=1)
        model.fit(train)
        return model, config, "supervised"
    if name == "rarity":
        from latmove_tgn.models.rarity import PairRarityScorer

        return PairRarityScorer(), {"prior_count_offset": 1}, "unsupervised streaming history"
    if name == "isolation_forest":
        from latmove_tgn.models.feature_models import IsolationForestScorer

        model = IsolationForestScorer(SEED, trees=200)
        model.estimator.set_params(n_jobs=1)
        clean_train = tuple(unlabel(batch) for batch in train)
        model.fit(clean_train)
        model.calibrate(clean_train)
        return model, {"trees": 200, "score_cdf": "train"}, "unsupervised"

    from latmove_tgn.models.gru import GRULinkScorer
    from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer
    from latmove_tgn.models.tgn import TGNScorer
    from latmove_tgn.models.tgn_attn import TGAttentionScorer
    from latmove_tgn.training.hybrid_trainer import (
        collect_expert_scores, train_fusion_head, train_temporal_expert,
    )
    from latmove_tgn.training.static_trainer_v3 import StaticGraphSAGEV3Scorer, train_static_graph

    config = {"hidden_dim": 32, "epochs": EPOCHS, "learning_rate": .001, "device": "cpu"}
    if name == "static_graphsage":
        config["learning_rate"] = .01
        model = StaticGraphSAGEV3Scorer(SEED, **config)
        train_static_graph(model, train, validation, work, patience=PATIENCE)
    elif name in HYBRIDS:
        participants = (experts["tgn_attn"], experts["gru"])
        if "train_references" not in experts:
            experts["train_references"] = collect_expert_scores(*participants, train)
        config.update(HYBRIDS[name])
        config["flow_coverage_index"] = None
        model = STARTGNHybridScorer(SEED, **config)
        model.bind_experts(*(copy.deepcopy(expert) for expert in participants), *experts["train_references"])
        train_fusion_head(model, train, validation, work, patience=PATIENCE)
    else:
        factory = {"gru": GRULinkScorer, "tgn_attn": TGAttentionScorer}.get(name, TGNScorer)
        config.update(TGN_ABLATIONS.get(name, {}))
        model = factory(SEED, **config)
        train_temporal_expert(model, train, validation, work, patience=PATIENCE, checkpoint_every=256)
        if name in ("gru", "tgn_attn"):
            experts[name] = model
    return model, {**config, "patience": PATIENCE}, "self-supervised, validation AP checkpoint selection"


def write_json(path, payload):
    with path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, allow_nan=False, indent=2) + "\n")


def publish(output, name, prediction_parts, metric, description):
    from latmove_tgn.evaluation.thresholds import apply_alert_threshold

    target = output / name
    target.mkdir()
    digests = {}
    for split, frame, scores, rule in prediction_parts:
        path = target / f"{split}_predictions.parquet"
        with path.open("xb") as handle:
            frame.select(KEYS).with_columns(
                pl.Series("anomaly_score", np.asarray(scores, dtype=np.float64)),
                pl.Series("is_alert", apply_alert_threshold(scores, rule)),
            ).write_parquet(handle)
        digests[path.name] = sha_file(path)
    manifest = {**description, "arm": name, "metrics": metric, "sha256": digests}
    write_json(target / "manifest.json", manifest)
    write_json(target / "complete.json", {"arm": name, "manifest_sha256": sha_file(target / "manifest.json"),
                                         "sha256": digests})
    print(json.dumps({"arm": name, "complete": True, "metrics": metric}), flush=True)


def run(dataset, output, stage, work):
    import sklearn
    import torch
    import xgboost
    from threadpoolctl import threadpool_limits

    from latmove_tgn.evaluation.event_metrics import compute_event_metrics
    from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget
    from latmove_tgn.training.cloud_guard import require_cloud

    require_cloud()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    manifest_path = dataset / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if manifest["dataset_hash"] != DATASET_SHA or manifest["split_counts"] != COUNTS:
        raise ValueError("Prepared benchmark identity or no-drop split counts changed")
    require_feature_order(manifest["feature_columns"])
    output.mkdir(parents=True, exist_ok=True)
    if any((output / name).exists() for name in STAGES[stage]):
        raise FileExistsError("Preserve existing predictions and use a fresh stage output directory")
    train = read_split(dataset, manifest, "train")
    validation = read_split(dataset, manifest, "validation")
    check_separation(train, validation)
    raw = train.select(AUTH_FEATURES).to_numpy()
    mean, std = raw.mean(axis=0), raw.std(axis=0)
    std = np.where(std < 1e-9, 1.0, std)
    train, train_batches = to_batches(train, mean, std)
    validation, validation_batches = to_batches(validation, mean, std)
    write_json(output / "stage.json", {
        "expected_arms": list(STAGES[stage]), "stage": stage, "seed": SEED, "dataset_hash": manifest["dataset_hash"],
        "prepared_manifest_sha256": sha_file(manifest_path), "model_training_source_sha256": SOURCE_SHA,
        "adapter_sha256": sha_file(Path(__file__)), "scaling_fit_split": "train", "mean": mean.tolist(),
        "std": std.tolist(), "platform": platform.platform(), "python": platform.python_version(),
        "packages": {"numpy": np.__version__, "polars": pl.__version__, "scikit-learn": sklearn.__version__,
                     "torch": torch.__version__, "xgboost": xgboost.__version__},
    })
    test = test_batches = None
    experts = {}
    with threadpool_limits(limits=1):
        for name in STAGES[stage]:
            print(json.dumps({"arm_start": name, "stage": stage}), flush=True)
            started = time.perf_counter()
            model, config, supervision = fit_arm(name, train_batches, validation_batches, work / name, experts)
            train_seconds = time.perf_counter() - started
            prime(model, train_batches)
            validation_scores = np.asarray(score(model, validation_batches), dtype=np.float64)
            rule = select_threshold_for_alert_budget(validation_scores, BUDGET)
            # Test features are first loaded only after the first arm has frozen its rule.
            # Every other arm's fit/validation receives no test arrays or previous metrics.
            if test is None:
                test = read_split(dataset, manifest, "test")
                check_separation(train, test)
                check_separation(validation, test)
                test, test_batches = to_batches(test, mean, std)
            test_scores = np.asarray(score(model, test_batches), dtype=np.float64)
            metrics = asdict(compute_event_metrics(test["label"].to_numpy(), test_scores, rule,
                                                   test["timestamp"].to_numpy()))
            metrics = {key: value for key, value in metrics.items() if not key.startswith("pr_")}
            metrics["test_alerts_per_million"] = (metrics["tp"] + metrics["fp"]) * 1_000_000 / test.height
            publish(output, name, (("validation", validation, validation_scores, rule),
                                    ("test", test, test_scores, rule)), metrics,
                    {"dataset_hash": manifest["dataset_hash"], "seed": SEED, "configuration": config,
                     "supervision": supervision, "validation_rule": asdict(rule), "train_seconds": train_seconds,
                     "fit_sample_sizes": {"train": train.height, "validation": validation.height, "test": test.height},
                     "training_source_sha256": SOURCE_SHA, "expert_identities": getattr(model, "expert_identities", None)})
            if hasattr(model, "reset_state"):
                model.reset_state()
    write_json(output / "stage_complete.json", {"stage": stage, "arms": list(STAGES[stage])})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--stage", choices=STAGES, required=True)
    args = parser.parse_args()
    run(args.dataset, args.output, args.stage, args.work)
