"""Reproduce the prespecified XGBoost-selected analyst queue, never full-stream Kev AP."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDY = ROOT / "results_tgn_jev_study"
REPLAY = STUDY / "kev_lanl_detection"
BUNDLE = REPLAY / "private_support_dataset_t4/kev-frozen-weights-and-code.bin"
KEY = ["event_id", "timestamp"]
META = [*KEY, "label"]
GATE = 0.1409430205821991
PINS = {
    BUNDLE: "ce684ba4995150507ce860354e16588a6731ebe05bdb9f9200a194e502c447c9",
    REPLAY / "run_replay.py": "dab5b2eae2d33bbe1107f3d698a814f779592ffcc1ba18cb93ac0dfa4b6d1286",
    REPLAY / "package_cloud.py": "40f8b4ff632798dfd03efc9b8b1cc8bcbbb457b620d95ea802f62b94a57560e7",
    REPLAY / "PROTOCOL.md": "6ec49975895d5239190ee40f1003f658d4c7c5d0c500edc96ea9a4cc9e9e4505",
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def roster():
    if any(sha(p) != expected for p, expected in PINS.items()):
        raise ValueError("source or frozen cloud roster bundle identity differs")
    with zipfile.ZipFile(BUNDLE) as z:
        if z.namelist().count("queue_keys.json") != 1:
            raise ValueError("ambiguous queue member")
        raw = z.read("queue_keys.json")
    keys = json.loads(raw)
    if (keys["gate"] != GATE or keys["membership_uses_labels"] is not False or
            [len(keys[s]) for s in ("validation", "test")] != [100, 152]):
        raise ValueError("wrong gate or queue coverage")
    return keys, hashlib.sha256(raw).hexdigest()


def project_queue(frame, selected, frozen):
    ordered = [tuple(item) for item in frozen]
    if list(selected) != ordered or len(set(ordered)) != len(ordered):
        raise ValueError("computed roster differs from pre-existing cloud bundle")
    wanted = pl.DataFrame(ordered, schema=frame.select(KEY).schema, orient="row")
    result = frame.join(wanted, on=KEY, how="semi", maintain_order="left")
    if result.select(KEY).rows() != ordered:
        raise ValueError("prepared rows differ from the frozen queue")
    return result


def infer():
    sys.path[:0] = [str(REPLAY), str(STUDY)]
    import package_cloud
    import run_replay as r

    keys, _ = roster()
    if (REPLAY / "queue").exists():
        raise FileExistsError("queue output exists; use verify or rebuild")
    frames, overlap, reference = r.audited_inputs()
    r.verify(r.CONTROL / "summary.json")
    summary = json.loads((r.CONTROL / "summary.json").read_bytes())
    arm = next(x for x in summary["rows"] if x["id"] == "xgboost_supervised-s42")
    if arm["threshold"] != GATE or arm["threshold_semantics"] != "inclusive" or r.XGB_THRESHOLD != GATE:
        raise ValueError("archived gate identity differs")
    # The local CLI asks for 'score'; the frozen cloud adapter reads the actual
    # pinned column 'anomaly_score'. It reconstructs the same inclusive gate.
    selected = package_cloud.queue_roster(frames, reference)
    parts = [project_queue(frames[s], selected[s], keys[s]).with_columns(pl.lit(s).alias("split"))
             for s in ("validation", "test")]
    r.run_predictions("queue", pl.concat(parts), overlap)


def compare(full, predictions, split, cutoff, frozen):
    if full["event_id"].n_unique() != full.height or not full["label"].is_in([0, 1]).all():
        raise ValueError("duplicate identity or invalid label")
    gated = full.filter(pl.col("xgboost") >= cutoff)
    if gated.select(KEY).rows() != [tuple(k) for k in frozen] or not gated.select(META).equals(predictions.select(META)):
        raise ValueError("queue identity, row order, split or labels differ")
    out = []
    for name, score in (("xgboost", gated["xgboost"]), ("base_tgn", gated["base_tgn"]),
                        ("kev_released", predictions["released_score"]), ("kev_tuned", predictions["tuned_score"])):
        values = score.to_numpy()
        if not np.isfinite(values).all() or np.any((values < 0) | (values > 1)):
            raise ValueError("invalid scores")
        out.append(dict(split=split, method=name, full_events=full.height, full_positives=int(full["label"].sum()),
                        queue_events=gated.height, queue_positives=int(gated["label"].sum()),
                        queue_unmatched=gated.height-int(gated["label"].sum()),
                        within_queue_AP=float(average_precision_score(gated["label"], values))))
    return out


def aggregate():
    sys.path.insert(0, str(ROOT))
    from results_tgn_jev_study.xgb_tgn_fixed import run_fixed_fusion as archived

    frozen, member_hash = roster()
    queue = REPLAY / "queue"
    raw_receipt = json.loads((queue / "receipt.json").read_bytes())
    pred_file = queue / "predictions.parquet"
    if (raw_receipt["sha256"] != sha(pred_file) or raw_receipt["rows"] != 252 or
        raw_receipt["protocol_sha256"] != PINS[REPLAY / "PROTOCOL.md"] or
        raw_receipt["implementation_sha256"] != PINS[REPLAY / "run_replay.py"] or
        raw_receipt["feature_batch_size"] != 1 or
        raw_receipt["xgboost_frozen_gate"] != {"threshold": GATE,"inclusive": True,"labels_used": False}):
        raise ValueError("GPU output receipt disagrees with frozen inference contract")
    pred = pl.read_parquet(pred_file)
    if (pred.height != 252 or pred["split"].to_list() != ["validation"]*100 + ["test"]*152 or
        pred["event_id"].n_unique() != 252 or pred["label"].sum() != raw_receipt["labeled_positives"]):
        raise ValueError("unexpected prediction size, splits, or identity")
    originals, hashes = archived._load(ROOT)  # reopens original model outputs, not runner selection
    rows = []
    for i, split, n, pos in ((2, "validation", 100052, 52), (3, "test", 250050, 50)):
        x = originals["xgboost_supervised-s42"][i]
        g = originals["tgn-s42"][i]
        if x.height != n or x["label"].sum() != pos or not x.select(META).equals(g.select(META)):
            raise ValueError("constituent split identities differ")
        full = x.select(*META, pl.col("anomaly_score").alias("xgboost")).with_columns(g["anomaly_score"].alias("base_tgn"))
        rows.extend(compare(full, pred.filter(pl.col("split")==split), split, GATE, frozen[split]))
    if rows[-1]["queue_positives"] != 37:
        raise ValueError("archived test reachability changed")
    csv = pl.DataFrame(rows).write_csv().encode("utf-8")
    receipt = dict(schema="lanl_kev_queue_triage/v1", selection="Inclusive raw seed-42 XGBoost gate; no labels used for membership.",
                   scope="AP within each separate queue only; not a full-cohort Kev AP or a new detector threshold.",
                   threshold=GATE, frozen_cloud_queue_keys_sha256=member_hash,
                   input_sha256={p.relative_to(ROOT).as_posix():v for p,v in PINS.items()},
                   original_score_members_sha256=hashes, local_queue_predictions_sha256=sha(pred_file),
                   local_queue_receipt_sha256=sha(queue/"receipt.json"), audit_adapter_sha256=sha(Path(__file__)),
                   inference_adapter="Immutable package_cloud.queue_roster reads anomaly_score; immutable run_replay.run_predictions scores unchanged eleven inputs.",
                   hardware=raw_receipt["cuda_gpu"], prediction_seconds=raw_receipt["prediction_seconds"],
                   output_sha256={"comparison.csv": hashlib.sha256(csv).hexdigest()})
    return csv, receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["infer", "rebuild", "verify"])
    p.add_argument("--out", type=Path, default=HERE)
    args = p.parse_args()
    if args.mode == "infer":
        return infer()
    contents, receipt = aggregate()
    csvpath, jsonpath = (args.out / name for name in ("comparison.csv", "receipt.json"))
    if args.mode == "verify":
        if csvpath.read_bytes() != contents or json.loads(jsonpath.read_bytes()) != receipt:
            raise ValueError("published aggregate/receipt differs from independent audit")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        if csvpath.exists() or jsonpath.exists():
            raise FileExistsError("refusing to replace generated evidence")
        with csvpath.open("xb") as f:
            f.write(contents)
        with jsonpath.open("x", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2, allow_nan=False)
            f.write("\n")
    print(f"{args.mode}: eight split-specific APs; comparison digest {receipt['output_sha256']['comparison.csv']}")


if __name__ == "__main__":
    main()
