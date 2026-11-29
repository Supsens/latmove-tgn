"""Compare returned LANL predictions on a fixed panel and an analyst alert queue.

This program does not train a model or infer scores. It reads completed prediction
files; a short run, mismatched event IDs, or a different test sample is an error.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "results_tgn_jev_study"
KEYS = ["event_id", "timestamp", "label"]
REF_SHA = "e229e250972636d027e1d03b74cf0df902f155ec788fc94ffb71e8fac5799490"
META_SHA = "d50f2d94f5c6cbfcb8651e6af681b719d14f0c3fa534bad294be9ef653c7e76a"
REF_SCORES = ["xgboost_score", "tgn_score", "fixed_hybrid_score"]
HEADS = ["released_score", "tuned_score"]


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def add_scores(candidates, source, cols):
    ids = candidates.select(KEYS)
    data = source.select(*KEYS, *cols)
    for f in (ids, data):
        if f["event_id"].n_unique() != f.height or any(f.null_count().row(0)):
            raise ValueError("duplicate event or missing value")
    if not np.isfinite(data.select(cols).to_numpy()).all():
        raise ValueError("nonfinite score")
    joined = candidates.join(data, on=KEYS, how="left", validate="1:1", maintain_order="left")
    if any(joined.select(cols).null_count().row(0)):
        raise ValueError("missing event or timestamp/annotation mismatch")
    return joined


def panel_keys(frame, count):
    keys = frame.select(KEYS).sort(["timestamp", "event_id"])
    pos = keys.filter(pl.col("label") == 1)
    neg = keys.filter(pl.col("label") == 0)
    rng = np.random.Generator(np.random.PCG64(42))
    return pl.concat([pos, neg[rng.choice(neg.height, count, replace=False)]]).sort(
        ["timestamp", "event_id"]
    )


def queue_hits(frame, score, reviews):
    if not 0 < reviews <= frame.height:
        raise ValueError("review capacity exceeds the queue")
    return frame.sort([score, "event_id"], descending=[True, False]).head(reviews)["label"].sum()


def run(args):
    ref_path = STUDY / "xgb_tgn_fixed/test_predictions.parquet"
    meta_path = STUDY / "xgb_tgn_fixed/summary.json"
    if sha(ref_path) != REF_SHA or sha(meta_path) != META_SHA:
        raise ValueError("reference differs from pinned archive export")
    ref = pl.read_parquet(ref_path)
    if ref.height != 250050 or ref["label"].sum() != 50:
        raise ValueError("unexpected historical test split")
    joined = ref
    columns = list(REF_SCORES)
    for path, incoming, name in [(args.logistic, "anomaly_score", "logistic_33"),
                                 (args.matched, "logistic_matched_score", "logistic_11")]:
        f = pl.read_parquet(path).rename({incoming: name})
        if f.height != ref.height:
            raise ValueError("short or oversized control file")
        joined = add_scores(joined, f, [name])
        columns.append(name)

    panel = panel_keys(ref, 1000)
    model_panel = pl.read_parquet(args.panel)
    if model_panel.height != panel.height or panel.height != 1050:
        raise ValueError("not the planned panel")
    panel = add_scores(add_scores(panel, joined, columns), model_panel, HEADS)
    metrics = [{"model": col, "test_events": panel.height, "annotated_events": 50,
                "unweighted_panel_AP": float(average_precision_score(panel["label"], panel[col]))}
               for col in [*columns, *HEADS]]

    gate = next(row for row in json.loads(meta_path.read_bytes())["rows"]
                if row["id"] == "xgboost_supervised-s42")
    if gate["threshold_semantics"] != "inclusive":
        raise ValueError("unexpected XGBoost threshold semantics")
    queue = ref.filter(pl.col("xgboost_score") >= gate["threshold"])
    predicted = pl.read_parquet(args.queue).filter(pl.col("split") == "test")
    if queue.height != 152 or queue["label"].sum() != 37 or predicted.height != queue.height:
        raise ValueError("not the complete archived XGBoost test queue")
    queue = add_scores(queue, predicted, HEADS)
    triage = [{"model": col, "queued": queue.height, "queue_matches": queue["label"].sum(),
               "reviews": 25, "matches_in_first_25": queue_hits(queue, col, 25)}
              for col in ["xgboost_score", *HEADS]]
    out = args.output
    out.mkdir(exist_ok=False, parents=True)
    panel.write_parquet(out / "panel_predictions.parquet")
    pl.DataFrame(metrics).write_csv(out / "panel_comparison.csv")
    pl.DataFrame(triage).write_csv(out / "queue_comparison.csv")
    inputs = [ref_path, meta_path, args.panel, args.queue, args.matched, args.logistic,
              STUDY / "lanl_head_to_head/PROTOCOL.md", Path(__file__)]
    receipt = {"inputs": {str(p.resolve().relative_to(ROOT)) if p.resolve().is_relative_to(ROOT)
                          else str(p): sha(p) for p in inputs},
               "outputs": {p.name: sha(p) for p in sorted(out.iterdir())},
               "scope": "Retrospective paired sample and conditional test queue. Neither yields standalone full-split Kev AP."}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return metrics, triage


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("panel", "queue", "logistic", "matched", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    print(json.dumps(run(parser.parse_args()), indent=2))
