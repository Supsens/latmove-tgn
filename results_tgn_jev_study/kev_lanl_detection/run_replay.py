"""Frozen offline Kev prediction replay; no fitting or target in model inputs."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import time
import zipfile

import numpy as np
import polars as pl


ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "results_tgn_jev_study"
HERE = STUDY / "kev_lanl_detection"
DATA = ROOT / ".build/flow-session/lanl-flow"
PROXY = STUDY / "kev_label_proxy"
FIT = STUDY / "kev_pointer_rtx3050_seed42"
CONTROL = STUDY / "xgb_tgn_fixed"
ARCHIVE = ROOT / "artifacts/portable/flow-controls-s42-slice03-output-v1/latmove-output/snapshot-1795509142957390585-c0960f36accd.bin"
VAL_MEMBER = "evidence/results/lanl-flow/runs/xgboost_supervised-s42/validation_scores.parquet"
DATA_HASH = "57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f"
XGB_THRESHOLD = 0.1409430205821991
EXPECTED = {"train": (100598, 598), "validation": (100052, 52), "test": (250050, 50)}
AUTH_FEATURES = (
    "pair_count", "source_recency", "destination_recency", "source_fan_out", "destination_fan_in",
    "source_failure_rate", "authentication_type_id", "logon_type_id", "self_loop", "current_failure", "pair_recency",
)
FEATURE_COLS = [f"feature_{name}" for name in AUTH_FEATURES]
KEYS = ["event_id", "timestamp"]
METADATA = [*KEYS, "label"]
QUESTION = "Does this authentication context resemble the published LANL red-team annotations?"
PINS = {
    "manifest.json": "5fd3c66b9b48618a931f7c08803f12cfebf023a3a22cca0e707a5c4dc3b57ae1",
    "train.parquet": "c91ef36b9c0f95b6c3bf572ade49680b128c795da72fa617f266092c321d4c88",
    "validation.parquet": "5d43aeb0c0d662801f90f0c47612faae3b0a638e30a2225cd7d893078354df7c",
    "test.parquet": "644cf132276de2179da515ea50f0e4dd4cae530d8cc042c76aec47878ad88132",
    "test_predictions.parquet": "e229e250972636d027e1d03b74cf0df902f155ec788fc94ffb71e8fac5799490",
    "summary.json": "d50f2d94f5c6cbfcb8651e6af681b719d14f0c3fa534bad294be9ef653c7e76a",
    "pilot_train.jsonl": "596edce992a6f0a7cdbde9d65b7c2613a2a718b9165d65dc4bf0a00ecc5267e3",
    "pilot_validation.jsonl": "0fd249a25f8ef7d93b75b40fec0a423f66263162dc92bf23ef04db9ddcddbf49",
    "metrics.json": "3892d4b4d69fcc6aa13370331922fa5d401d8ec76611a55623d6dba1b46d7d29",
    "tuned_pointer_head.safetensors": "3ae667378c2a6230fcf98163ce0354f1ca68665f470c06d5f1b5dc9789cbb327",
    "controls_archive": "c0960f36accd214ff0df33b3c42d37fcaeb500b5392528e222dc365c79e5a86b",
    "controls_validation_member": "1b9bccc29fc8bdec2fd2f3ac11322f90918a4063303e0560b7a9f3cc02068649",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path, key=None):
    if digest(path) != PINS[key or path.name]:
        raise ValueError(f"pinned digest mismatch: {path}")


def dump_new(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
        stream.write("\n")


def panel_indices(labels, unmatched_count, seed):
    labels = np.asarray(labels)
    if labels.ndim != 1 or not np.isin(labels, [0, 1]).all():
        raise ValueError("labels must be binary")
    matched = np.flatnonzero(labels == 1)
    unmatched = np.flatnonzero(labels == 0)
    selected = np.random.Generator(np.random.PCG64(seed)).choice(unmatched, unmatched_count, replace=False)
    return np.sort(np.concatenate([matched, selected]))


def queue_indices(scores, threshold):
    scores = np.asarray(scores)
    if scores.ndim != 1 or not np.isfinite(scores).all() or not np.isfinite(threshold):
        raise ValueError("non-finite or wrongly shaped scores/threshold")
    return np.flatnonzero(scores >= threshold)


def request_from_row(row):
    state = {field: float(row[f"feature_{field}"]) for field in AUTH_FEATURES}
    if not np.isfinite(list(state.values())).all():
        raise ValueError("non-finite causal feature")
    return {"state": state, "questions": {"published_annotation": {"type": "noul", "instructions": QUESTION}}}


def audited_inputs():
    verify(DATA / "manifest.json")
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    if manifest["dataset_hash"] != DATA_HASH or manifest["feature_columns"][:len(FEATURE_COLS)] != FEATURE_COLS:
        raise ValueError("wrong dataset or feature schema")
    frames = {}
    for split, expected in EXPECTED.items():
        path = DATA / f"{split}.parquet"
        verify(path)
        f = pl.read_parquet(path, columns=[*METADATA, *FEATURE_COLS])
        if (f.height, f["label"].sum()) != expected or not f["label"].is_in([0, 1]).all():
            raise ValueError(f"unexpected split counts for {split}")
        if f["event_id"].n_unique() != f.height or not f.select(KEYS).equals(f.sort(["timestamp", "event_id"]).select(KEYS)):
            raise ValueError(f"duplicate or out-of-order IDs in {split}")
        if not f.select(pl.all_horizontal(pl.col(FEATURE_COLS).is_finite().fill_null(False)).all()).item():
            raise ValueError(f"non-finite feature in {split}")
        if frames and list(frames.values())[-1]["timestamp"].max() >= f["timestamp"].min():
            raise ValueError("nonchronological cohorts")
        frames[split] = f
    overlap = {}
    for source in ("train", "validation"):
        path = PROXY / f"{source}.jsonl"
        verify(path, f"pilot_{source}.jsonl")
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        pilot = pl.DataFrame([{
            "event_id": int(row["_meta"]["id"]), "timestamp": int(row["_meta"]["group_id"]),
            "label": int(row["questions"]["published_annotation"]["label"]),
            **{f"feature_{k}": float(v) for k, v in row["state"].items()},
        } for row in rows]).select(*METADATA, *FEATURE_COLS).sort(["timestamp", "event_id"])
        overlaps = {split: frame.filter(pl.col("event_id").is_in(pilot["event_id"].implode())) for split, frame in frames.items()}
        if not overlaps[source].equals(pilot) or any(f.height for split, f in overlaps.items() if split != source):
            raise ValueError(f"prior {source} rows fail identity, feature, label, or overlap check")
        overlap[source] = {split: f.height for split, f in overlaps.items()}
    verify(CONTROL / "test_predictions.parquet")
    reference_test = pl.read_parquet(CONTROL / "test_predictions.parquet")
    if not frames["test"].select(METADATA).equals(reference_test.select(METADATA)):
        raise ValueError("test events differ from bound comparison")
    return frames, overlap, reference_test


def prepare_panel(frames, overlap):
    selection = frames["test"][panel_indices(frames["test"]["label"], 1000, 42)]
    target = HERE / "panel"
    target.mkdir(exist_ok=False)
    path = target / "selection.parquet"
    selection.select(METADATA).write_parquet(path)
    dump_new(target / "selection.json", {"schema": "kev_lanl_panel_selection/v1", "dataset_hash": DATA_HASH,
              "method": "all 50 matched annotations plus 1000 uniformly sampled unmatched test rows, PCG64(42), without replacement",
              "row_order": "timestamp,event_id ascending", "overlap": overlap, "selected_rows": selection.height,
              "selected_annotated": selection["label"].sum(), "sha256": digest(path), "input_sha256": PINS["test.parquet"]})
    print(f"Panel locked: {selection.height} rows; SHA256 {digest(path)}", flush=True)


def load_panel(test):
    target = HERE / "panel"
    selection_file = target / "selection.parquet"
    selection_meta = json.loads((target / "selection.json").read_text(encoding="utf-8"))
    if digest(selection_file) != selection_meta["sha256"]:
        raise ValueError("saved panel selection digest mismatch")
    locked = pl.read_parquet(selection_file)
    select = test[panel_indices(test["label"], 1000, 42)]
    if not select.select(METADATA).equals(locked):
        raise ValueError("saved selection differs from frozen sampling rule")
    return select


def load_queue(frames, reference_test):
    verify(CONTROL / "summary.json")
    summary = json.loads((CONTROL / "summary.json").read_text(encoding="utf-8"))
    xgb = next(r for r in summary["rows"] if r["id"] == "xgboost_supervised-s42")
    if xgb["threshold"] != XGB_THRESHOLD or xgb["threshold_semantics"] != "inclusive":
        raise ValueError("XGBoost cutoff mismatch")
    verify(ARCHIVE, "controls_archive")
    with zipfile.ZipFile(ARCHIVE) as archive:
        member = archive.read(VAL_MEMBER)
    if hashlib.sha256(member).hexdigest() != PINS["controls_validation_member"]:
        raise ValueError("archived validation score member mismatch")
    val = pl.read_parquet(BytesIO(member), columns=[*KEYS, "score"])
    test = reference_test.select(*KEYS, pl.col("xgboost_score").alias("score"))
    combined = []
    for split, scores, count in (("validation", val, 100), ("test", test, 152)):
        if not frames[split].select(KEYS).equals(scores.select(KEYS)):
            raise ValueError(f"XGBoost score row IDs do not align for {split}")
        indices = queue_indices(scores["score"], XGB_THRESHOLD)
        if len(indices) != count:
            raise ValueError(f"unexpected frozen XGBoost alert count for {split}")
        combined.append(frames[split][indices].with_columns(pl.lit(split).alias("split")))
    return pl.concat(combined)


class FrozenKev:
    def __init__(self):
        import run_kev_pointer_pilot as pilot
        from safetensors.torch import load_file

        self.pilot = pilot
        torch = pilot.torch
        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise RuntimeError("this replay requires the original BF16 CUDA scoring route")
        torch.cuda.reset_peak_memory_stats()
        base, release = ROOT / ".build/kev-local-base", ROOT / ".build/kev-local-release"
        pilot.verify_pinned_files(release, base)
        verify(FIT / "metrics.json")
        verify(FIT / "tuned_pointer_head.safetensors")
        ck = pilot.Checkpoint(str(release))
        if ck.meta.base_revision != pilot.BASE or ck.meta.base != "Qwen/Qwen3.5-0.8B-Base":
            raise ValueError("released backbone identity mismatch")
        self.released_temperature = ck.meta.temperature
        ck.meta.base = str(base)
        ck.meta.base_revision = None
        self.tok, self.model = ck.load("cuda", pilot.LoadOptions(dtype=torch.bfloat16, merge=True, backend="torch"))
        self.model.requires_grad_(False)
        self.released = {key: value.detach().cpu().clone() for key, value in self.model.head.state_dict().items()}
        self.tuned = load_file(FIT / "tuned_pointer_head.safetensors", device="cpu")

    def encode(self, frame):
        if frame.columns != FEATURE_COLS:
            raise ValueError("model scorer requires feature-only input")
        p = self.pilot
        for row in frame.iter_rows(named=True):
            req = p.SystemOneRequest.model_validate(request_from_row(row))
            rec, metadata = p.to_record(req)
            if metadata[0]["keys"] != ["false", "true"]:
                raise ValueError("unexpected output order")
            yield self.model.encode(self.tok, rec, strict=True)

    def score(self, frame, name):
        enc = list(self.encode(frame))
        features = self.pilot.extract_features(self.model, enc, 1, name)
        result = []
        for state, temperature in ((self.released, self.released_temperature), (self.tuned, 1.0)):
            self.model.head.load_state_dict(state)
            self.model.head.temperature = temperature
            scores = self.pilot.probabilities(self.model.head, features, "cuda")
            result.append(scores.numpy())
        return result, max(len(item["ids"]) for item in enc)


def run_predictions(arm, frame, overlap):
    from sklearn.metrics import average_precision_score

    out = HERE / arm
    path = out / "predictions.parquet"
    if path.exists() or (out / "receipt.json").exists():
        raise FileExistsError(f"existing evidence, refusing to overwrite: {out}")
    start = time.perf_counter()
    scorer = FrozenKev()
    begin_prediction = time.perf_counter()
    (released, tuned), max_tokens = scorer.score(frame.select(FEATURE_COLS), arm)
    prediction_seconds = time.perf_counter() - begin_prediction
    pred = frame.select(*(["split"] if arm == "queue" else []), *METADATA).with_columns(
        pl.Series("released_score", released, dtype=pl.Float64), pl.Series("tuned_score", tuned, dtype=pl.Float64),
    )
    if arm == "queue":
        out.mkdir(exist_ok=False)
    pred.write_parquet(path)
    torch = scorer.pilot.torch
    receipt = {"schema": f"kev_lanl_{arm}/v1", "scope": "retrospective published annotation membership, not attack probability",
               "dataset_hash": DATA_HASH, "sha256": digest(path), "implementation_sha256": digest(Path(__file__)),
               "protocol_sha256": digest(HERE / "PROTOCOL.md"), "rows": pred.height, "labeled_positives": pred["label"].sum(),
               "input_digests": PINS, "overlap": overlap, "feature_names": AUTH_FEATURES,
               "question": QUESTION, "feature_batch_size": 1, "max_token_count": max_tokens,
               "cuda_gpu": torch.cuda.get_device_name(), "torch": torch.__version__,
               "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
               "prediction_seconds": prediction_seconds, "elapsed_seconds": time.perf_counter()-start,
               "released_temperature": scorer.released_temperature, "tuned_temperature": 1.0,
               "kev_source_commit": scorer.pilot.SOURCE, "kev_adapter_revision": scorer.pilot.RELEASE,
               "qwen_base_revision": scorer.pilot.BASE, "backbone_weights_sha256": scorer.pilot.PINNED_FILES}
    if arm == "panel":
        receipt["panel_selection_sha256"] = digest(out / "selection.parquet")
        receipt["nonweighted_sampled_panel_ap_only"] = {
            "released": average_precision_score(pred["label"].to_numpy(), released),
            "tuned": average_precision_score(pred["label"].to_numpy(), tuned),
        }
    else:
        receipt["xgboost_frozen_gate"] = {"threshold": XGB_THRESHOLD, "inclusive": True, "labels_used": False}
    dump_new(out / "receipt.json", receipt)
    print(json.dumps({k: receipt[k] for k in ("schema", "rows", "labeled_positives", "sha256", "prediction_seconds", "elapsed_seconds")}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare-panel", "panel", "queue"))
    args = parser.parse_args()
    frames, overlap, reference_test = audited_inputs()
    if args.mode == "prepare-panel":
        return prepare_panel(frames, overlap)
    frame = load_panel(frames["test"]) if args.mode == "panel" else load_queue(frames, reference_test)
    run_predictions(args.mode, frame, overlap)


if __name__ == "__main__":
    main()
