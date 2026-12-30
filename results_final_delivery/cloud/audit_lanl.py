"""Verify the two downloaded Kaggle logistic controls on the canonical LANL sample. No fitting."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.external_auth_scorecard import KEYS, evaluate_scores, sha


def require(ok, message):
    if not ok:
        raise ValueError(message)


def audit(out):
    base = Path(__file__).resolve().parent
    archive = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
    archive_hash = sha(archive)
    require(archive_hash == "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08", "LANL archive")
    keys = []
    seen_ids = set()
    with ZipFile(archive) as z:
        for split, n, pos in (("train",100598,598),("validation",100052,52),("test",250050,50)):
            k = pl.read_parquet(BytesIO(z.read("dataset/" + split + ".parquet")), columns=KEYS).sort("timestamp","event_id")
            ids = set(k["event_id"].to_list())
            require(k.height == len(ids) == n and k["label"].sum() == pos and not ids & seen_ids, split)
            require(not keys or keys[-1]["timestamp"].max() < k["timestamp"].min(), split + " chronology")
            seen_ids |= ids
            keys.append(k)
    rows, provenance = [], {}
    for stage, scorecol, field, version in [("logistic_lanl","anomaly_score","row",1),("matched_lanl","logistic_matched_score","result",2)]:
        folder = base / "raw" / stage
        provider = json.loads((folder / "kaggle_run_receipt.json").read_bytes())
        require(provider["summary_sha256"] == sha(folder / "summary.json"), stage + " provider receipt")
        for line in (folder / "SHA256SUMS").read_text().splitlines():
            digest, filename = line.split()
            require(digest == sha(folder / filename), filename)
        report = json.loads((folder / "summary.json").read_bytes())[field]
        arrays = []
        for idx, split in enumerate(("validation","test"), 1):
            pred = pl.read_parquet(folder / (split + "_predictions.parquet"))
            require(keys[idx].equals(pred.select(KEYS)), stage + " canonical " + split + " key order")
            scores = pred[scorecol].to_numpy()
            require(np.isfinite(scores).all(), stage + " finite")
            arrays.append(scores)
        row = evaluate_scores(stage, arrays[0], keys[-1]["label"].to_numpy(), arrays[1], 100)
        require(abs(row["test_AP"] - report["average_precision"]) < 1e-12 and row["tp"] == report["true_alerts"] and
                row["fp"] == report["false_alerts"] and row["threshold"] == report["threshold"] and
                row["threshold_rule"] == report["threshold_semantics"] and row["validation_alerts"] == report["validation_alerts"], stage)
        rows.append(row)
        provenance[stage] = {"version": version, "kernel": provider["kernel"], "receipt_sha256": sha(folder / "kaggle_run_receipt.json")}
    out.mkdir(parents=True, exist_ok=False)
    pl.DataFrame(rows).write_csv(out / "comparison.csv")
    receipt = {"provider":provenance, "archive_sha256": archive_hash, "comparison_sha256": sha(out/"comparison.csv"),
               "verified": "Three chronological nonoverlapping ID sets, canonical ordered validation/test IDs, timestamps, annotations, finite scores, independently recomputed AP, validation thresholds, counts and test confusion."}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="New directory; will not overwrite")
    audit(p.parse_args().out)
