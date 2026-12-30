"""Recompute public scorecards from frozen, private predictions without retraining."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results_final_delivery/supervised_temporal_shadow_v1"
ARMS = ("graph", "neural_no_graph", "logistic", "xgb_current", "xgb_history")
POP = {"lanl_validation": (100052, 52), "lanl_test": (250050, 50),
       "synthetic_transfer": (90000, 42300)}
KEYS = ["event_id", "timestamp", "label"]


def measures(labels, scores, cutoff, semantics):
    """Noninterpolated AP over tied groups and count-based metrics at a frozen rule."""
    y, s = np.asarray(labels), np.asarray(scores)
    if (not len(y) or y.ndim != 1 or s.shape != y.shape or not np.isin(y, (0, 1)).all()
            or not np.isfinite(s).all() or np.any((s < 0) | (s > 1))
            or semantics not in ("inclusive", "strict") or not 0 <= cutoff <= 1):
        raise ValueError("Invalid scores, labels, or threshold rule")
    rank = np.argsort(-s, kind="stable")
    seq = s[rank]
    ends = np.flatnonzero(np.r_[seq[1:] != seq[:-1], True])
    cum = np.cumsum(y[rank], dtype=np.int64)[ends]
    positives = int(cum[-1])
    ap = (float(np.dot(np.diff(cum, prepend=0), cum / (ends + 1)) / positives)
          if positives else None)
    flags = s >= cutoff if semantics == "inclusive" else s > cutoff
    count = int(flags.sum())
    hits = int(y[flags].sum())
    return {"events": len(y), "positives": positives, "average_precision": ap,
            "matches": hits, "misses": positives - hits, "unmatched": count - hits,
            "alerts": count, "recall": hits / positives if positives else None,
            "precision": hits / count if count else None, "queue_per_million": 1e6 * count / len(y)}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def canonical():
    archive = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
    if digest(archive) != "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08":
        raise ValueError("LANL canonical split archive changed")
    frames = {}
    with ZipFile(archive) as z:
        for split in ["validation", "test"]:
            b = z.read("dataset/" + split + ".parquet")
            frames["lanl_" + split] = pl.read_parquet(io.BytesIO(b), columns=KEYS)
    base = ROOT / "results_final_delivery/cloud/raw/prep/synthetic-auth"
    frames["synthetic_transfer"] = pl.read_parquet(base / "test.parquet", columns=KEYS)
    return frames


def build(out):
    if out.exists():
        raise FileExistsError(out)
    rules = json.loads((STUDY / "rules.json").read_bytes())
    source_hashes = {"rules.json": digest(STUDY / "rules.json")}
    frames = canonical()
    all_rows, daily = [], []
    for cohort, (n, positives) in POP.items():
        path = STUDY / (cohort + ".parquet")
        source_hashes[path.name] = digest(path)
        f = pl.read_parquet(path)
        if (not f.select(KEYS).equals(frames[cohort]) or len(f) != n or f["label"].sum() != positives
                or f["event_id"].n_unique() != n or not f["timestamp"].is_sorted()):
            raise ValueError("Prediction identity, chronology or population mismatch: " + cohort)
        y, days = f["label"].to_numpy(), f["timestamp"].to_numpy() // 86400
        for arm in ARMS:
            s = f[arm].to_numpy()
            cutoff = rules[arm]["threshold"]
            how = rules[arm]["threshold_semantics"]
            row = measures(y, s, cutoff, how)
            if cohort == "lanl_validation":
                cap = (n * 1000) // 1000000
                if row["alerts"] > cap or row["alerts"] != rules[arm]["achieved_alert_count"]:
                    raise ValueError("Transfer cutoff violates validation cap")
                # Validate the budget boundary independently (a stricter tie may underfill it).
                edge = np.partition(s, n-cap)[n-cap]
                expected = s >= edge if np.count_nonzero(s >= edge) <= cap else s > edge
                actual = s >= cutoff if how == "inclusive" else s > cutoff
                if not np.array_equal(expected, actual):
                    raise ValueError("Frozen decision set differs from validation order statistic")
            all_rows.append({"cohort": cohort, "arm": arm, **row})
            for day in np.unique(days):
                ix = days == day
                daily.append({"cohort": cohort, "day": int(day), "arm": arm,
                              **measures(y[ix], s[ix], cutoff, how)})
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in [("comparison.csv", all_rows), ("daily.csv", daily)]:
        with (out / name).open("w", encoding="utf-8", newline="") as stream:
            w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    receipt = {"schema": "supervised-shadow-publication/v1", "input_sha256": source_hashes,
               "output_sha256": {f: digest(out/f) for f in ("comparison.csv", "daily.csv")}}
    (out/"receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out)
