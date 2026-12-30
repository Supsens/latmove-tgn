"""CPU refits of the archived TGN and supervised tree under development masks."""
# ruff: noqa: E402

import argparse
import gzip
import json
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
from pathlib import Path

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

from protocol import BUDGET, HERE, PINS, check, id_hash, jobs, partitions, read, sha

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np
import sklearn
import torch
import xgboost
from sklearn.metrics import average_precision_score

from latmove_tgn.config import PathConfig
from latmove_tgn.contracts import AlertEdge, AuthEvent, EventBatch
from latmove_tgn.data.splits import group_atomic_batches
from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)
from latmove_tgn.features.causal_features import CausalFeatureState, FeatureVocabulary
from latmove_tgn.features.scaling import feature_statistics, standardize
from latmove_tgn.models.base import ModelBatch, replay_batches
from latmove_tgn.models.feature_models import XGBoostScenarioScorer
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.paths.builder import build_paths

torch.set_num_threads(1)


def provenance():
    modules = [
        "contracts",
        "config",
        "data/splits",
        "features/causal_features",
        "features/scaling",
        "features/message_encoder",
        "training/negative_sampling",
        "models/base",
        "models/tgn",
        "models/feature_models",
        "evaluation/thresholds",
        "paths/builder",
        "paths/scoring",
    ]
    files = [ROOT / f"src/latmove_tgn/{m}.py" for m in modules]
    files += [HERE / p for p in ("train.py", "protocol.py", "DESIGN.md")]
    return {
        "sha256": {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in files},
        "python": platform.python_version(),
        "torch": torch.__version__,
        "numpy": np.__version__,
        "sklearn": sklearn.__version__,
        "xgboost": xgboost.__version__,
    }


def clean(row):
    # No principal, path, technique or attack label enters the feature state or TGN.
    return AuthEvent(row.i, row.time, "", row.src, row.dst, row.auth, row.logon, row.success)


def design(parts):
    vocab = FeatureVocabulary.fit(clean(r) for r in parts[0])
    history = CausalFeatureState(vocab)
    matrices = []
    for rows in parts:
        batches = []
        for events in group_atomic_batches(clean(r) for r in rows):
            batches.append(ModelBatch(events, history.transform(events)))
            history.observe(events)
        check(
            [e.event_id for b in batches for e in b.events.events] == [r.i for r in rows],
            "Batch order mismatch",
        )
        check(all(e.label == 0 for b in batches for e in b.events.events), "Tainted graph input")
        matrices.append(batches)
    mean, std = feature_statistics(matrices[0])
    scaled = tuple(standardize(b, mean, std) for b in matrices)
    metadata = {
        "vocabulary": asdict(vocab),
        "mean": mean.tolist(),
        "std": std.tolist(),
        "id_sha256": [id_hash(r.i for r in part) for part in parts],
        "feature_sha256": [
            sha(np.vstack([b.features for b in p]).astype("<f8").tobytes()) for p in scaled
        ],
        "batches": [len(b) for b in scaled],
    }
    return scaled, metadata


def supervised(batches, training):
    labels = {r.i: r.label for r in training}
    return tuple(
        ModelBatch(
            EventBatch(tuple(replace(e, label=labels[e.event_id]) for e in b.events.events)),
            b.features,
        )
        for b in batches
    )


def execute(model, seed, scaled, parts):
    train, validation, test = scaled
    if model == "TGN":
        scorer = TGNScorer(
            seed,
            epochs=10,
            hidden_dim=32,
            learning_rate=0.01,
            neighbor_limit=10,
            negative_count=1,
            device="cpu",
        )
        scorer.fit(train)
        fingerprint = scorer.parameter_fingerprint
    else:
        scorer = XGBoostScenarioScorer(seed, n_estimators=200, max_depth=4, learning_rate=0.1)
        scorer.estimator.set_params(n_jobs=1)
        scorer.fit(supervised(train, parts[0]))

        def fingerprint():
            return sha(scorer.estimator.get_booster().save_raw())

    frozen = fingerprint()
    scorer.reset_state()
    for batch in train:
        scorer.observe(batch)
    calibration = replay_batches(scorer, validation)
    rule = select_threshold_for_alert_budget(calibration, BUDGET)
    scores = replay_batches(scorer, test)
    check(fingerprint() == frozen, "Weights changed during replay")
    if model == "TGN":
        check(scorer.observed_event_ids == [r.i for part in parts for r in part], "State order")
    flags = apply_alert_threshold(scores, rule)
    edges = tuple(
        AlertEdge(
            str(r.i), r.time, r.src, r.dst, float(s), rule.threshold, rule.threshold_semantics
        )
        for r, s, flag in zip(parts[2], scores, flags, strict=True)
        if flag
    )
    config = PathConfig(min_hops=2, max_hops=5, max_gap_seconds=1800, beam_width=20)
    paths = [[int(i) for i in p.event_ids] for p in build_paths(edges, config)]
    return {
        "weights_sha256": frozen,
        "losses": getattr(scorer, "training_losses", []),
        "validation": calibration.tolist(),
        "rule": asdict(rule),
        "test": scores.tolist(),
        "alerts": len(edges),
        "paths": paths,
        "ap": float(average_precision_score([r.label for r in parts[2]], scores)),
    }


def fit(key, out):
    started = time.monotonic()
    fixture, arm, fold, seed = key
    raw = (ROOT / "data/scenarios" / PINS[fixture][0] / "authchain.csv").read_bytes()
    rows = read(fixture, raw)
    parts = partitions(rows, fixture, arm, fold)
    scaled, metadata = design(parts)
    result = {"key": key, "source": sha(raw), "code": provenance(), "design": metadata}
    for model in ("XGBoost", "TGN"):
        result[model] = execute(model, seed, scaled, parts)
    path = out / ("-".join(map(str, key)) + ".json.gz")
    payload = json.dumps(result, separators=(",", ":"), allow_nan=False).encode()
    path.write_bytes(gzip.compress(payload, mtime=0))
    return path.name, round(time.monotonic() - started, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New directory for 42 fit records")
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fit, key, args.out) for key in jobs()]
        for n, future in enumerate(as_completed(futures), start=1):
            name, seconds = future.result()
            print(f"{n}/{len(futures)} {name} completed in {seconds} s", flush=True)


if __name__ == "__main__":
    main()
