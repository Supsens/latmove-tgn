"""Run the registered two-arm authentication-only validation pilot."""

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import polars as pl
import torch
from sklearn.metrics import average_precision_score

from latmove_tgn.contracts import AuthEvent, EventBatch
from latmove_tgn.features.causal_features import CausalFeatureState, FeatureVocabulary
from latmove_tgn.features.scaling import feature_statistics, standardize
from latmove_tgn.models.base import ModelBatch, replay_batches
from latmove_tgn.models.tgn import TGNScorer

EVENT_FIELDS = (
    "event_id", "timestamp", "source_user", "source_host", "destination_host",
    "authentication_type", "logon_type", "success", "label",
)
PROTOCOL = Path("docs/phase2/tgn-jev-protocol-2026-11-24.md")
PREFIX_ROWS = 3000


def file_hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_prefix(path: Path, *, preserve_positives: bool) -> pl.DataFrame:
    frame = pl.read_parquet(path, columns=EVENT_FIELDS).sort("timestamp", "event_id")
    prefix = frame.filter(pl.col("label") == 0) if preserve_positives else frame
    if len(prefix) < PREFIX_ROWS:
        raise ValueError(f"{path} has fewer than {PREFIX_ROWS} eligible prefix rows")
    cutoff = prefix["timestamp"][PREFIX_ROWS - 1]
    selected = pl.col("timestamp") <= cutoff
    if preserve_positives:
        positive_times = frame.filter(pl.col("label") == 1)["timestamp"].unique().to_list()
        selected = selected | pl.col("timestamp").is_in(positive_times)
    return frame.filter(selected)


def batches(frame: pl.DataFrame, history: CausalFeatureState) -> tuple[ModelBatch, ...]:
    result = []
    for group in frame.partition_by("timestamp", maintain_order=True):
        timestamp = EventBatch(tuple(AuthEvent(**row) for row in group.iter_rows(named=True)))
        result.append(ModelBatch(timestamp, history.transform(timestamp)))
        history.observe(timestamp)
    return tuple(result)


def pilot(dataset: Path, output: Path, device: str, seed: int = 42) -> None:
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but PyTorch cannot reach the GPU")
    torch.set_num_threads(1)
    inputs = [dataset / name for name in ("manifest.json", "train.parquet", "validation.parquet")]
    source_paths = [
        Path(__file__).resolve().relative_to(Path.cwd()),
        Path("src/latmove_tgn/models/tgn.py"),
        Path("src/latmove_tgn/features/causal_features.py"),
        Path("src/latmove_tgn/features/counterfactual_auth.py"),
        Path("src/latmove_tgn/features/scaling.py"),
        Path("src/latmove_tgn/training/negative_sampling.py"),
        PROTOCOL,
    ]
    input_hashes = {path.name: file_hash(path) for path in inputs}
    source_hashes = {path.as_posix(): file_hash(path) for path in source_paths}
    train = load_prefix(inputs[1], preserve_positives=False)
    validation = load_prefix(inputs[2], preserve_positives=True)
    if set(validation["label"].unique()) != {0, 1}:
        raise ValueError("validation AP requires both classes")
    vocabulary = FeatureVocabulary.fit(AuthEvent(**row) for row in train.iter_rows(named=True))
    state = CausalFeatureState(vocabulary)
    training_batches = batches(train.with_columns(pl.lit(0).alias("label")), state)
    validation_batches = batches(validation.with_columns(pl.lit(0).alias("label")), state)
    mean, std = feature_statistics(training_batches)
    training_batches = standardize(training_batches, mean, std)
    validation_batches = standardize(validation_batches, mean, std)

    params = {"seed": seed, "hidden_dim": 32, "learning_rate": 0.001, "epochs": 1, "device": device}
    output.mkdir(parents=True, exist_ok=False)
    train.select("event_id", "timestamp").write_parquet(output / "training_ids.parquet")
    predictions = validation.select("event_id", "timestamp", "label")
    measurements = {}
    for name, corrected in (("reused_positive_features", False), ("recomputed_features", True)):
        started = time.perf_counter()
        scorer = TGNScorer(**params)
        scorer.fit_auth_comparison(training_batches, vocabulary, mean, std, recompute=corrected)
        if device == "cuda":
            torch.cuda.synchronize()
        fit_seconds = time.perf_counter() - started
        scorer.save(output / f"{name}.pt")
        restored = TGNScorer.load(output / f"{name}.pt")
        if restored.parameter_fingerprint() != scorer.parameter_fingerprint():
            raise RuntimeError(f"checkpoint round-trip failed: {name}")
        for batch in training_batches:
            scorer.observe(batch)
        before = scorer.parameter_fingerprint()
        scores = replay_batches(scorer, validation_batches)
        if scorer.parameter_fingerprint() != before:
            raise RuntimeError("validation changed model weights")
        predictions = predictions.with_columns(pl.Series(name, scores))
        measurements[name] = {
            "validation_ap": float(average_precision_score(validation["label"].to_numpy(), scores)),
            "fit_seconds": fit_seconds,
            "training_loss": scorer.training_losses[-1],
            "weights_verified": True,
        }
        print(name, measurements[name], flush=True)
    predictions.write_parquet(output / "validation_predictions.parquet")
    labels = validation["label"]
    receipt = {
        "scope": "two-arm retrospective case-control validation pilot",
        "parameters": params,
        "runtime": {"platform": platform.platform(), "torch": str(torch.__version__),
                    "gpu": torch.cuda.get_device_name() if device == "cuda" else None},
        "input_hashes": input_hashes,
        "source_hashes": source_hashes,
        "training_rows": len(train),
        "validation_rows": len(validation),
        "validation_positive_rows": int(labels.sum()),
        "measurements": measurements,
        "artifacts": {path.name: file_hash(path) for path in sorted(output.iterdir())},
    }
    with (output / "receipt.json").open("x", encoding="utf-8") as file:
        json.dump(receipt, file, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--seed", type=int, choices=range(42, 47), default=42)
    args = parser.parse_args()
    pilot(args.dataset, args.output, args.device, args.seed)
