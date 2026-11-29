"""Canonical TGN comparison with source-bound caches and explicit resume receipts.

Run as `python -m cloud.phase2.run_matrix DATASET --output ... --cache ...` on cloud.
No monkey-patching or mutation of the historical runner's mapping/signatures.
"""

import argparse
import hashlib
import json
import math
import os
import time
from pathlib import Path

import torch

from cloud.phase2.identity import ABLATIONS, digest_json, expert_identity, source_identity
from cloud.star_v3.run_matrix import GRID, dump, evaluate, load_data
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.training.checkpoint import load_torch_checkpoint
from latmove_tgn.training.cloud_guard import require_cloud
from latmove_tgn.training.hybrid_trainer import (
    TrainingInterrupted,
    clean_batches,
    train_temporal_expert,
    validation_ap,
)


def make_scorer(name, seed, hp, epochs=20):
    return TGNScorer(seed=seed, epochs=epochs, device="cpu", **hp, **ABLATIONS[name])


def verify_complete(directory: Path):
    marker = json.loads((directory / "complete.json").read_text())
    for name, expected in marker["artifact_hashes"].items():
        target = (directory / name).resolve()
        if not target.is_relative_to(directory.resolve()):
            raise ValueError("artifact path escapes run directory")
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f"completed artifact hash mismatch: {name}")


def run(dataset: Path, output: Path, cache: Path, epochs: int = 20, models=None):
    require_cloud()
    deadline = float(os.environ.get("STAR_TGN_DEADLINE", "nan"))
    if not math.isfinite(deadline) or not 0 < deadline - time.time() <= 10 * 3600:
        raise ValueError("a future STAR_TGN_DEADLINE within ten hours is required")
    if not 1 <= epochs <= 20:
        raise ValueError("epochs must be 1..20")
    names = list(ABLATIONS) if models is None else list(models)
    if not names or any(name not in ABLATIONS for name in names):
        raise ValueError(f"models must be a non-empty subset of {sorted(ABLATIONS)}")
    if len(set(names)) != len(names):
        raise ValueError("models must not contain duplicates")
    root = Path(__file__).resolve().parents[2]
    source = source_identity(root)
    data, protocol = load_data(dataset)
    definition = {"format": "phase2-canonical-v1", "source": source,
                  "dataset_hash": protocol["dataset_hash"], "epochs": epochs,
                  "protocol_sha256": hashlib.sha256(
                      (root / "docs/phase2/research-protocol.md").read_bytes()).hexdigest(),
                  "models": ABLATIONS, "grid": GRID, "seeds": list(range(42, 47))}
    runset = digest_json(definition)
    output = output / runset
    cache = cache / source["sha256"] / runset
    dump(output / "runset.json", definition)

    def fitted(name, seed, hp):
        identity = expert_identity(source["sha256"], protocol["dataset_hash"],
                                   name, seed, hp, epochs)
        work = cache / name / identity
        checkpoint = work / "training.pt"
        prior = load_torch_checkpoint(checkpoint) if checkpoint.exists() else None
        started = time.perf_counter()
        model = make_scorer(name, seed, hp, epochs)
        train_temporal_expert(model, data["train"], data["validation"], work, patience=3)
        receipt = {"expert_identity": identity, "source_hash": source["sha256"],
                   "cache": str(work), "flags": model.ablation_flags,
                   "invocation": "fresh" if prior is None else
                       "loaded-completed" if prior["completed"] else "resumed",
                   "invocation_seconds": time.perf_counter() - started,
                   "parameter_fingerprint": model.parameter_fingerprint()}
        dump(work / f"receipt-{time.time_ns()}.json", receipt)
        return model, receipt

    for name in names:
        selection = output / f"{name}-selection.json"
        if selection.exists():
            choice = json.loads(selection.read_text())["chosen"]
        else:
            trials = []
            for hp in GRID:
                model, receipt = fitted(name, 42, hp)
                trials.append({"configuration": hp, "receipt": receipt,
                               "validation_ap": validation_ap(
                                   model, clean_batches(data["train"]), data["validation"])})
                dump(output / f"{name}-trials.json", trials)
            best = min(trials, key=lambda t: (-t["validation_ap"],
                       t["configuration"]["hidden_dim"], t["configuration"]["learning_rate"]))
            choice = best["configuration"]
            dump(selection, {"chosen": choice, "trials": trials, "selection_split": "validation"})
        for seed in range(42, 47):
            target = output / "runs" / f"{name}-s{seed}"
            if (target / "complete.json").exists():
                verify_complete(target)
                continue
            model, receipt = fitted(name, seed, choice)
            provenance = {**protocol, "phase2_runset": runset, "training_receipt": receipt}
            evaluate(model, data, provenance, target, name, seed,
                     {**choice, **ABLATIONS[name]}, receipt["invocation_seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--models", default=None,
                        help="comma-separated subset of canonical models; default all four")
    args = parser.parse_args()
    torch.set_num_threads(1)
    models = None if args.models is None else args.models.split(",")
    try:
        run(args.dataset, args.output, args.cache, args.epochs, models)
    except TrainingInterrupted as error:
        print(str(error), flush=True)
        raise SystemExit(75)
