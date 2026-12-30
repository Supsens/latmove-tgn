"""Reproduce the preregistered offline rarity + corrected TGN validation comparison."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
from collections import Counter
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from statistics import mean

import polars as pl
import scipy
import sklearn
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score

from scripts.audit_tgn_feature_pilot import audit
from scripts.lab_evidence import FILE_DIGESTS, PILOT, SEEDS

PREPARED = Path(".build/flow-session/lanl-flow")
RESULTS = Path("results_tgn_jev_study/mentor_fusion")
PLAN = RESULTS / "PLAN-2026-11-24.md"
KEYS = ("event_id", "timestamp")
PAIR = ("timestamp", "source_host", "destination_host")
METRICS = ("corrected_tgn_ap", "pair_rarity_ap", "hybrid_ap", "hybrid_minus_tgn_ap")
PairObservation = tuple[int, str, str]


def file_digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def training_pair_rarity(
    train: Sequence[PairObservation], validation: Sequence[PairObservation]
) -> list[float]:
    """Score directed pairs from strictly earlier selected training events only."""
    train = sorted(train)
    if any(prev[0] > current[0] for prev, current in pairwise(validation)):
        raise ValueError("Validation rows must be in chronological order")
    counts: Counter[tuple[str, str]] = Counter()
    scores = []
    cursor = 0
    for timestamp, source, destination in validation:
        while cursor < len(train) and train[cursor][0] < timestamp:
            _, previous_source, previous_destination = train[cursor]
            counts[previous_source, previous_destination] += 1
            cursor += 1
        scores.append(1 / (1 + counts[source, destination]))
    return scores


def fixed_rank_fusion(first: Sequence[float], second: Sequence[float]) -> list[float]:
    """Average the two offline average-rank fractions; no fitted weights."""
    if len(first) == 0 or len(first) != len(second):
        raise ValueError("Fusion inputs must be non-empty and aligned")
    first_ranks = rankdata(first, method="average")
    second_ranks = rankdata(second, method="average")
    return ((first_ranks + second_ranks - 1) / (2 * len(first))).tolist()


def select_matched(prepared: pl.DataFrame, reference: pl.DataFrame) -> pl.DataFrame:
    """Use archived key order and require exact key/label equality."""
    joined = reference.select(*KEYS).join(
        prepared, on=list(KEYS), how="inner", validate="1:1", maintain_order="left"
    )
    if not joined.select(reference.columns).equals(reference):
        raise ValueError("Prepared ordered keys or labels do not match the pilot archive")
    return joined


def compute(root: Path) -> tuple[list[dict], dict, dict]:
    source = Path(__file__).resolve().relative_to(root.resolve()).as_posix()
    hashes = {
        path: file_digest(root / path)
        for path in (PLAN.as_posix(), source, "scripts/audit_tgn_feature_pilot.py")
    }
    receipts = {}
    for seed in SEEDS:
        folder = Path(PILOT) / f"seed{seed}"
        relative = (folder / "receipt.json").as_posix()
        receipt_bytes = (root / relative).read_bytes()
        if (
            hashlib.sha256(receipt_bytes.replace(b"\r\n", b"\n")).hexdigest()
            != FILE_DIGESTS[relative]
        ):
            raise ValueError(f"Archived receipt changed: {relative}")
        hashes[relative] = hashlib.sha256(receipt_bytes).hexdigest()
        receipts[seed] = receipt = json.loads(receipt_bytes)
        for filename, digest in receipt["artifacts"].items():
            hashes[(folder / filename).as_posix()] = digest
    for filename, digest in receipts[SEEDS[0]]["input_hashes"].items():
        relative = (PREPARED / filename).as_posix()
        hashes[relative] = file_digest(root / relative)
        if hashes[relative] != digest:
            raise ValueError(f"Prepared input changed: {relative}")
    checked = audit(root / PILOT)

    first = root / PILOT / f"seed{SEEDS[0]}"
    selected_train = pl.read_parquet(first / "training_ids.parquet")
    selected_validation = pl.read_parquet(
        first / "validation_predictions.parquet", columns=[*KEYS, "label"]
    )
    prepared_train = pl.read_parquet(root / PREPARED / "train.parquet", columns=["event_id", *PAIR])
    prepared_validation = pl.read_parquet(
        root / PREPARED / "validation.parquet", columns=["event_id", *PAIR, "label"]
    )
    train = select_matched(prepared_train, selected_train)
    validation = select_matched(prepared_validation, selected_validation)
    labels = validation["label"].to_numpy()
    rarity = training_pair_rarity(train.select(*PAIR).rows(), validation.select(*PAIR).rows())
    rarity_ap = float(average_precision_score(labels, rarity))

    rows = []
    for seed, archived in zip(SEEDS, checked["runs"], strict=True):
        path = root / PILOT / f"seed{seed}/validation_predictions.parquet"
        scores = pl.read_parquet(path)["recomputed_features"].to_list()
        corrected_ap = archived["recomputed_features"]
        hybrid_ap = float(average_precision_score(labels, fixed_rank_fusion(scores, rarity)))
        rows.append(
            {
                "seed": seed,
                "corrected_tgn_ap": corrected_ap,
                "pair_rarity_ap": rarity_ap,
                "hybrid_ap": hybrid_ap,
                "hybrid_minus_tgn_ap": hybrid_ap - corrected_ap,
            }
        )
    changes = [row["hybrid_minus_tgn_ap"] for row in rows]
    summary = {
        "scope": "Retrospective validation only; fixed 50:50 offline score-rank fusion",
        "training_events": train.height,
        "validation_events": validation.height,
        "validation_positives": int(labels.sum()),
        "seeds": list(SEEDS),
        "mean": {metric: mean(row[metric] for row in rows) for metric in METRICS},
        "improved_seeds": sum(change > 0 for change in changes),
        "tied_seeds": sum(change == 0 for change in changes),
        "worse_seeds": sum(change < 0 for change in changes),
    }
    provenance = {
        "sha256_inputs": hashes,
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "polars": pl.__version__,
            "scipy": scipy.__version__,
            "sklearn": sklearn.__version__,
            "device": "cpu; archived weights verified but never loaded or trained",
        },
    }
    return rows, summary, provenance


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.root / RESULTS
    names = ["per_seed.csv", "summary.json", "provenance.json"]
    if any((output / name).exists() for name in names):
        parser.error("Output already exists; reproduce in a fresh --output directory")
    rows, summary, provenance = compute(args.root)
    output.mkdir(parents=True, exist_ok=True)
    with (output / names[0]).open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["seed", *METRICS], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with (output / names[1]).open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, allow_nan=False, indent=2)
        handle.write("\n")
    provenance["sha256_outputs"] = {name: file_digest(output / name) for name in names[:2]}
    with (output / names[2]).open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(provenance, handle, allow_nan=False, indent=2)
        handle.write("\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
