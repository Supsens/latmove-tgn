"""Read only the frozen in-domain LR, base TGN and XGBoost. Never fit or score."""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
CLOUD = ROOT / "results_final_delivery/cloud"
KEYS = ["event_id", "timestamp", "label"]
ARMS = ("lr", "tgn", "xgb")
SPLITS = ("train", "validation", "test")
SIZES = {"lanl": ((100598, 598), (100052, 52), (250050, 50)),
         "external": ((71891, 14037), (18109, 8523), (90000, 42300))}


def checked_file(path, digest):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"source digest mismatch: {path.name}")
    return path


def check_partitions(frames, sizes):
    seen = set()
    last = None
    for keys, (count, positives) in zip(frames, sizes, strict=True):
        if (keys.columns != KEYS or any(not t.is_integer() for t in keys.dtypes)
                or keys.height != count or sum(keys.null_count().row(0))
                or keys["event_id"].n_unique() != count
                or set(keys["label"].unique()) != {0, 1} or keys["label"].sum() != positives
                or not keys.equals(keys.sort("timestamp", "event_id"))):
            raise ValueError("invalid canonical keys, chronology, labels or count")
        ids = set(keys["event_id"].to_list())
        if seen & ids or (last is not None and last >= keys["timestamp"].min()):
            raise ValueError("canonical split IDs or clocks overlap")
        last = keys["timestamp"].max()
        seen.update(ids)


def combine(keys, predictions):
    if set(predictions) != set(ARMS):
        raise ValueError("three specified score arms required")
    cols = []
    for name in ARMS:
        frame = predictions[name]
        if (not set(KEYS) <= set(frame.columns) or keys.schema != frame.select(KEYS).schema
                or not keys.equals(frame.select(KEYS))):
            raise ValueError(f"{name}: canonical identity or row order differs")
        if "anomaly_score" not in frame.columns:
            raise ValueError(f"{name}: missing probability score")
        scores = frame["anomaly_score"]
        if (not scores.dtype.is_float() or scores.null_count() or
                not np.isfinite(scores.to_numpy()).all() or scores.min() < 0 or scores.max() > 1):
            raise ValueError(f"{name}: invalid probability score")
        cols.append(scores.cast(pl.Float64).alias(name))
    return keys.with_columns(cols)


def _lanl():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from results_tgn_jev_study.xgb_tgn_fixed import run_fixed_fusion as snapshot

    files = {}

    def pin(path, digest):
        files[path.relative_to(ROOT).as_posix()] = digest
        return checked_file(path, digest)

    provider_folder = CLOUD / "raw/logistic_lanl"
    provider = json.loads(pin(provider_folder / "kaggle_run_receipt.json",
        "110e74f63ff7e4356696692cc8ec4032139354b10617974b6e48ef2a56c48e3d").read_bytes())
    summary = json.loads(pin(provider_folder / "summary.json", provider["summary_sha256"]).read_bytes())
    src = summary["provenance"]
    if (summary["row"]["id"] != "logistic_supervised-s42" or len(summary["fit"]["features"]) != 33
            or summary["sample_sizes"]["train"]["events"] != 100598
            or src["dataset_hash"] != snapshot.DATASET_SHA or src["snapshot_sha256"] != snapshot.ARCHIVE_SHA):
        raise ValueError("incorrect LANL logistic cohort, score or run identity")
    archive = pin(ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin", src["input_sha256"])
    keys = []
    with ZipFile(archive) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("duplicate LANL archive members")
        for split in SPLITS:
            member = f"dataset/{split}.parquet"
            payload = z.read(member)
            if hashlib.sha256(payload).hexdigest() != src["input_member_hashes"][member]:
                raise ValueError(f"LANL canonical member digest mismatch: {split}")
            keys.append(pl.read_parquet(io.BytesIO(payload), columns=KEYS))
    check_partitions(keys, SIZES["lanl"])
    pin(Path(snapshot.__file__), "2f3923dff447d4262c5de6ff15b4787893f4d96e54adcbc21422c24688ab6165")
    models, members = snapshot._load(ROOT)  # archive, plan, audit, original manifests & score members
    for path, digest in [(ROOT / snapshot.ARCHIVE, snapshot.ARCHIVE_SHA),
                         (ROOT / snapshot.AUDIT, snapshot.AUDIT_SHA), (snapshot.PLAN, snapshot.PLAN_SHA)]:
        files[path.relative_to(ROOT).as_posix()] = digest
    result = []
    for i, split in enumerate(SPLITS[1:], start=1):
        filename = split + "_predictions.parquet"
        lr = pl.read_parquet(pin(provider_folder / filename, src["output_sha256"][filename]),
                             columns=KEYS + ["anomaly_score"])
        result.append(combine(keys[i], {"lr": lr, "tgn": models["tgn-s42"][i+1],
                                        "xgb": models["xgboost_supervised-s42"][i+1]}))
    return *result, {"dataset_hash": src["dataset_hash"], "clock_unit": "second",
                     "clock_origin": "start of LANL capture",
                     "score_run_ids": {"lr": "logistic_supervised-s42", "tgn": "tgn-s42",
                                       "xgb": "xgboost_supervised-s42"},
                     "file_sha256": files, "score_archive_member_sha256": members,
                     "split_archive_member_sha256": {f"dataset/{s}.parquet": src["input_member_hashes"][f"dataset/{s}.parquet"]
                                                     for s in SPLITS},
                     "archived_test_ap": {"lr": summary["row"]["average_precision"],
                                          "tgn": models["tgn-s42"][1]["average_precision"],
                                          "xgb": models["xgboost_supervised-s42"][1]["average_precision"]}}


def _external():
    release = CLOUD / "external_classical_graph_ablation_attention_v1"
    files = {}

    def pin(path, digest):
        files[path.relative_to(ROOT).as_posix()] = digest
        return checked_file(path, digest)

    rec = json.loads(pin(release / "receipt.json",
        "022fab117ec0461c797bb53eb003a45c68cb93f837553f542da4ea8d727b2e5f").read_bytes())
    with pin(release / "comparison.csv", rec["comparison_sha256"]).open(newline="", encoding="utf-8") as stream:
        ap = {r["model"]: float(r["test_AP"]) for r in csv.DictReader(stream)}
    # Match complete project-relative names, not basenames or the archived machine's path.
    marker = "/results_final_delivery/cloud/raw/"
    raw_inputs = {p["file"].replace("\\", "/").split(marker, 1)[1]: p["sha256"]
                  for p in rec["input_file_hashes"] if marker in p["file"].replace("\\", "/")}
    raw = CLOUD / "raw"
    prep = "prep/synthetic-auth/"
    manifest = json.loads(pin(raw / (prep + "manifest.json"), raw_inputs[prep + "manifest.json"]).read_bytes())
    keys = []
    for split in SPLITS:
        name = split + ".parquet"
        digest = manifest["parquet_sha256"][name]
        if split != "train" and digest != raw_inputs[prep + name]:
            raise ValueError(f"external canonical hash differs: {split}")
        keys.append(pl.read_parquet(pin(raw / (prep + name), digest), columns=KEYS))
    check_partitions(keys, SIZES["external"])
    refs = {"lr": ("classical", "logistic"), "tgn": ("graph", "tgn"),
            "xgb": ("classical", "xgboost_supervised")}
    result = []
    for i, split in enumerate(SPLITS[1:], start=1):
        frames = {}
        for arm, (stage, model) in refs.items():
            rel = f"{stage}/arms/{model}/{split}_predictions.parquet"
            frames[arm] = pl.read_parquet(pin(raw / rel, raw_inputs[rel]), columns=KEYS+["anomaly_score"])
        result.append(combine(keys[i], frames))
    return *result, {"dataset_hash": manifest["dataset_hash"], "clock_unit": "second",
                     "clock_origin": manifest["split_boundaries"]["origin"],
                     "clock_policy": manifest["time_policy"],
                     "score_run_ids": {arm: stage + "/" + name for arm, (stage, name) in refs.items()},
                     "file_sha256": files, "archived_test_ap": {arm: ap[model] for arm, (_, model) in refs.items()}}


def load(study):
    if study == "external":
        return _external()
    if study == "lanl":
        return _lanl()
    raise ValueError("unknown study; expected lanl or external")
