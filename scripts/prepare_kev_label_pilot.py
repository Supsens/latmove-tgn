"""Prepare a sanitized typed-decision pilot on published annotation membership.

The target is whether LANL published a matching label. Prediction of this
target cannot establish attack probability or the correctness of an alert.
"""

import argparse
import hashlib
import json
from pathlib import Path

import polars as pl
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from latmove_tgn.features.causal_features import FEATURE_NAMES

FEATURES = tuple(f"feature_{name}" for name in FEATURE_NAMES)
QUESTION = "Does this authentication context resemble the published LANL red-team annotations?"


def sample_split(path: Path, cap: int) -> pl.DataFrame:
    frame = pl.read_parquet(path, columns=["event_id", "timestamp", "label", *FEATURES])
    positives = frame.filter(pl.col("label") == 1)
    count = min(len(positives), cap)
    if count < 16:
        raise ValueError("the label-membership pilot needs at least 16 positives per split")
    negatives = frame.filter(pl.col("label") == 0)
    return pl.concat([positives.sample(count, seed=42), negatives.sample(count, seed=42)]).sort(
        "timestamp", "event_id"
    )


def write_requests(rows: pl.DataFrame, target: Path, split: str) -> None:
    with target.open("x", encoding="utf-8") as stream:
        for row in rows.iter_rows(named=True):
            record = {
                "state": {name.removeprefix("feature_"): row[name] for name in FEATURES},
                "questions": {"published_annotation": {
                    "type": "noul",
                    "instructions": QUESTION,
                    "label": bool(row["label"]),
                    "src": "lanl-published-annotation-membership",
                }},
                "_meta": {
                    "id": str(row["event_id"]),
                    "group_id": str(row["timestamp"]),
                    "variant": "clean",
                    "source": f"lanl-retrospective-{split}",
                },
            }
            stream.write(json.dumps(record, allow_nan=False) + "\n")


def prepare(dataset: Path, output: Path) -> None:
    train = sample_split(dataset / "train.parquet", 128)
    validation = sample_split(dataset / "validation.parquet", 52)
    if train["timestamp"].max() >= validation["timestamp"].min():
        raise ValueError("training must precede validation")
    if set(train["event_id"]) & set(validation["event_id"]):
        raise ValueError("train and validation IDs overlap")
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
    model.fit(train.select(FEATURES).to_numpy(), train["label"].to_numpy())
    scores = model.predict_proba(validation.select(FEATURES).to_numpy())[:, 1]
    ap = float(average_precision_score(validation["label"].to_numpy(), scores))
    output.mkdir(parents=True, exist_ok=False)
    write_requests(train, output / "train.jsonl", "train")
    write_requests(validation, output / "validation.jsonl", "validation")
    validation.select("event_id", "timestamp", "label").with_columns(
        pl.Series("logistic_proxy_score", scores)
    ).write_parquet(output / "logistic_validation.parquet")
    receipt = {
        "scope": "public annotation membership, retrospective and case-control",
        "label_zero": "missing a published positive annotation, actual attack status unknown",
        "seed": 42,
        "training_observations": len(train),
        "validation_observations": len(validation),
        "logistic_validation_ap": ap,
        "sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(output.iterdir())
        },
    }
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.dataset, args.output)
