"""Verify five matched pilot runs and regenerate the descriptive seed summary."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

import polars as pl
from sklearn.metrics import average_precision_score

ARMS = ("reused_positive_features", "recomputed_features")
ARTIFACTS = {"training_ids.parquet", "validation_predictions.parquet",
             *(f"{arm}.pt" for arm in ARMS)}


def audit(root: Path) -> dict:
    rows = []
    input_hashes = None
    input_ids = None
    validation_ids = None
    runtime = None
    for seed in range(42, 47):
        folder = root / f"seed{seed}"
        receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
        expected = {"seed": seed, "hidden_dim": 32, "learning_rate": 0.001,
                    "epochs": 1, "device": "cpu"}
        if receipt["parameters"] != expected:
            raise ValueError(f"seed {seed} has an unexpected configuration")
        if set(receipt["artifacts"]) != ARTIFACTS:
            raise ValueError(f"seed {seed} has an unexpected artifact inventory")
        for name, value in receipt["artifacts"].items():
            if Path(name).name != name:
                raise ValueError("artifact is not a local filename")
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != value:
                raise ValueError(f"seed {seed} artifact hash mismatch: {name}")
        train = pl.read_parquet(folder / "training_ids.parquet")
        predictions = pl.read_parquet(folder / "validation_predictions.parquet")
        keys = predictions.select("event_id", "timestamp", "label")
        if train["event_id"].n_unique() != len(train) or keys["event_id"].n_unique() != len(keys):
            raise ValueError(f"seed {seed} has duplicate event IDs")
        if len(train) != receipt["training_rows"] or len(keys) != receipt["validation_rows"]:
            raise ValueError(f"seed {seed} row counts do not match the receipt")
        if int(keys["label"].sum()) != receipt["validation_positive_rows"]:
            raise ValueError(f"seed {seed} label counts do not match the receipt")
        if seed == 42:
            input_hashes, runtime = receipt["input_hashes"], receipt["runtime"]
            input_ids, validation_ids = train, keys
        elif (receipt["input_hashes"] != input_hashes or receipt["runtime"] != runtime
              or not train.equals(input_ids) or not keys.equals(validation_ids)):
            raise ValueError(f"seed {seed} is not paired on the same inputs and execution device")
        labels = keys["label"].to_numpy()
        scores = {arm: float(average_precision_score(labels, predictions[arm].to_numpy()))
                  for arm in ARMS}
        for arm, value in scores.items():
            recorded_ap = receipt["measurements"][arm]["validation_ap"]
            if not math.isclose(value, recorded_ap, rel_tol=0.0, abs_tol=1e-12):
                raise ValueError(f"seed {seed} validation AP does not match: {arm}")
        rows.append({"seed": seed, **scores, "change": scores[ARMS[1]] - scores[ARMS[0]]})
    return {
        "scope": "descriptive five-seed replication on the same retrospective validation rows",
        "runtime": runtime,
        "runs": rows,
        "mean": {key: mean(row[key] for row in rows) for key in (*ARMS, "change")},
        "minimum_change": min(row["change"] for row in rows),
        "maximum_change": max(row["change"] for row in rows),
        "positive_seeds": sum(row["change"] > 0 for row in rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(audit(args.root), indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            file.write(result + "\n")
    print(result)
