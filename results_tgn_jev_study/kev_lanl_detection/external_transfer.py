"""Replay the two frozen LANL heads on the second, public synthetic-auth benchmark."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import time

import numpy as np
import polars as pl

import cloud_replay as gpu


r = gpu.protocol
SOURCE = "codewithdaniel1/synthetic-enterprise-auth-logs/2"
DATASET_HASH = "3920cfe0063eb2eca9b98cf961fb4de72fb8acead0b83d74698b3a18934ca7c0"
EXPECTED = {"train": 71891, "validation": 18109, "test": 90000}
FROZEN_SPLIT_SHA = {
    "train.parquet": "bf7c7120565eb570e996a31b02c99c7bf82044161288fb59b05ac223e45cb00d",
    "validation.parquet": "92eae08b6d8bb10b48e97a01de7e81039f6c897f4795a7723b8588e127c0355a",
    "test.parquet": "fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e",
}
CHUNK = 4096


def read_features(root, preparer):
    path = root / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if (manifest["source"], manifest["dataset_hash"], manifest["preparer_sha256"], manifest["feature_columns"]) != (SOURCE, DATASET_HASH, r.digest(preparer), r.FEATURE_COLS):
        raise ValueError("unexpected source, feature schema, or preparer")
    if manifest["split_counts"] != EXPECTED or manifest["positive_counts"]["test"] != 42300 or manifest["parquet_sha256"] != FROZEN_SPLIT_SHA:
        raise ValueError("incorrect full split geometry")
    frames = {}
    all_ids = set()
    last_time = None
    for split, count in EXPECTED.items():
        src = root / f"{split}.parquet"
        if r.digest(src) != manifest["parquet_sha256"][src.name]:
            raise ValueError("normalized data artifact digest mismatch")
        frame = pl.read_parquet(src, columns=[*r.METADATA, *r.FEATURE_COLS])
        if frame.height != count or frame["label"].sum() != manifest["positive_counts"][split] or not frame["label"].is_in([0, 1]).all():
            raise ValueError("split does not match the normalized manifest")
        if last_time is not None and last_time >= frame["timestamp"].min():
            raise ValueError("split timestamp ranges are not chronological and disjoint")
        if not frame.select(r.KEYS).equals(frame.sort(["timestamp", "event_id"]).select(r.KEYS)):
            raise ValueError("input event order drift")
        ids = set(frame["event_id"].to_list())
        if len(ids) != count or ids & all_ids:
            raise ValueError("duplicate or overlapping event IDs")
        all_ids |= ids
        last_time = frame["timestamp"].max()
        if hashlib.sha256("".join(f"{x}\n" for x in frame["event_id"]).encode()).hexdigest() != manifest["event_id_sha256"][split]:
            raise ValueError("normalized event lineage differs")
        frames[split] = frame
    return frames, manifest


def run(dataset, workspace, out, max_seconds, resume):
    started = time.monotonic()
    out.mkdir(parents=True, exist_ok=False)
    frames, manifest = read_features(dataset, workspace / "prepare_synthetic_auth.py")
    r.dump_new(out / "dataset_manifest.json", manifest)
    train_features = frames.pop("train").select(r.FEATURE_COLS)
    scorer = gpu.Scorer(workspace)
    precision = scorer.verify_device_route(train_features)
    r.dump_new(out / "precision_parity.json", precision)
    torch = gpu.torch
    identity = {
        "schema": "synthetic_auth_frozen_kev_transfer/v1", "source": SOURCE,
        "dataset_hash": manifest["dataset_hash"], "parquet_sha256": manifest["parquet_sha256"],
        "preparer_sha256": manifest["preparer_sha256"], "source_sha256": r.digest(Path(__file__)),
        "worker_sha256": r.digest(workspace / "cloud_replay.py"),
        "unchanged_lanl_question": r.QUESTION, "scored_option": "true",
        "scope": "Frozen model transfer to a synthetic dataset with a different label definition; no real-world efficacy or attack-calibration claim.",
        "features": r.AUTH_FEATURES, "chunk": CHUNK, "weight_precision": scorer.dtype,
        "gpu": torch.cuda.get_device_name(), "capability": list(torch.cuda.get_device_capability()),
        "torch": torch.__version__, "python": platform.python_version(), "numpy": np.__version__, "polars": pl.__version__,
        "kev_source": gpu.pilot.SOURCE, "kev_release": gpu.pilot.RELEASE, "qwen_base": gpu.pilot.BASE,
        "saved_head_sha256": r.PINS["tuned_pointer_head.safetensors"],
    }
    identity = json.loads(json.dumps(identity))
    r.dump_new(out / "execution.json", identity)
    if resume:
        if identity != json.loads((resume / "execution.json").read_text()):
            raise ValueError("resume mismatch")
        previous = json.loads((resume / "training_parity.json").read_text())
        batch, measurements = previous["chosen_batch"], previous["candidate_measurements"]
    else:
        batch, measurements = gpu.benchmark(scorer, train_features)
    r.dump_new(out / "training_parity.json", {"chosen_batch": batch, "candidate_measurements": measurements})
    fingerprint = hashlib.sha256(json.dumps({**identity, "batch": batch}, sort_keys=True).encode()).hexdigest()
    print(f"Frozen exact original prompt; approved {scorer.dtype} geometry batch={batch}", flush=True)
    progress = {split: 0 for split in frames}
    joined = {}
    for split, frame in frames.items():
        dest = out / split
        dest.mkdir()
        blocks = []
        for offset in range(0, frame.height, CHUNK):
            if time.monotonic() - started >= max_seconds:
                r.dump_new(out / "completion.json", {"status": "partial", "rows": progress, "fingerprint": fingerprint})
                print(f"Partial, no performance claim: {progress}", flush=True)
                return
            raw = frame.slice(offset, CHUNK)
            name = f"part-{offset:06d}.parquet"
            info = {"split": split, "offset": offset, "batch": batch, "fingerprint": fingerprint}
            prior = resume / split / name if resume else None
            pred = gpu.read_part(prior, raw, info) if prior is not None and prior.exists() else gpu.predictions(scorer, raw, batch)
            gpu.commit_part(pred, dest / name, info)
            blocks.append(gpu.read_part(dest / name, raw, info))
            progress[split] += raw.height
            print(f"{split}: {progress[split]}/{frame.height} verified rows", flush=True)
        joined[split] = pl.concat(blocks)
        joined[split].write_parquet(out / f"{split}_predictions.parquet")
    m = {col: gpu.threshold_metrics(joined["validation"], joined["test"], col) for col in ("released_score", "tuned_score")}
    r.dump_new(out / "completion.json", {"status": "complete", "rows": progress, "fingerprint": fingerprint,
               "test_metrics": m, "elapsed_seconds": time.monotonic()-started,
               "predictions_sha256": {f"{split}_predictions.parquet": r.digest(out / f"{split}_predictions.parquet") for split in joined}})
    print(json.dumps(m), flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--dataset", type=Path, required=True)
    args.add_argument("--workspace", type=Path, required=True)
    args.add_argument("--output", type=Path, required=True)
    args.add_argument("--resume", type=Path)
    args.add_argument("--max-seconds", type=int, default=6900)
    cli = args.parse_args()
    run(cli.dataset, cli.workspace, cli.output, cli.max_seconds, cli.resume)
