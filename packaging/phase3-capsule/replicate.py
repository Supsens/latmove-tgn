"""Refit the two AuthChain prefix heads from synthetic retained features."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
from pathlib import Path
import struct
import sys

import numpy as np
from sklearn.metrics import average_precision_score
from xgboost import XGBClassifier


SHIFT = 28_800
BASE = Path(__file__).resolve().parent


def review(scores, ids, routes, cuts, shifts, budget):
    """Return (row, shift, rank) of one best version per route in each shift."""
    representatives = {s: {} for s in shifts}
    if not (len(scores) == len(ids) == len(routes) == len(cuts)) or budget < 0:
        raise ValueError("Unaligned candidate inputs or invalid budget")
    for i, (score, cid, route, cut) in enumerate(zip(scores, ids, routes, cuts)):
        shift = int(cut) // SHIFT * SHIFT
        pool = representatives[shift]
        key = (-float(score), cid, i)
        if route not in pool or key < pool[route]:
            pool[route] = key
    return [(row, shift, rank) for shift, pool in sorted(representatives.items())
            for rank, (_, _, row) in enumerate(sorted(pool.values())[:budget], 1)]


def digest(body):
    return hashlib.sha256(body).hexdigest()


def checked(name, manifest):
    path = BASE / name
    if digest(path.read_bytes()) != manifest["sha256"][name]:
        raise ValueError(f"Input digest mismatch: {name}")
    return path


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(out):
    manifest = json.loads((BASE / "manifest.json").read_bytes())
    checked("replicate.py", manifest)
    if tuple(sys.version_info[:2]) != (3, 11):
        raise ValueError("Use Python 3.11 with the pinned requirements")
    for name, expected in manifest["dependencies"].items():
        if importlib.metadata.version(name) != expected:
            raise ValueError(f"Use pinned dependency {name}=={expected}")
    config = json.loads(checked("config.json", manifest).read_bytes())
    shifts = range(config["evaluation_from"] // SHIFT * SHIFT, manifest["evaluation_end"], SHIFT)
    budget = config["reviews_per_8h"]
    with np.load(checked("development.npz", manifest), allow_pickle=False) as arr:
        development, labels = arr["features"], arr["labels"]
    with np.load(checked("holdout.npz", manifest), allow_pickle=False) as arr:
        holdout, keys, ids, routes, cuts = (arr[k] for k in ("features", "pairs", "ids", "routes", "replay_cut"))
    if development.dtype != np.float32 or holdout.dtype != np.float32 or any(
            m.ndim != 2 or m.shape[1] != 7 or not np.isfinite(m).all() for m in (development, holdout)):
        raise ValueError("Expected seven finite float32 features")
    heads = [XGBClassifier(**config["tree"]).fit(development[:, :width], labels) for width in (5, 7)]
    scores = [head.predict_proba(holdout[:, :width])[:, 1] for width, head in zip((5, 7), heads)]
    queues = [review(s, ids, routes, cuts, shifts, budget) for s in scores]
    ledger = hashlib.sha256()
    for pair, s1, s2 in zip(keys, *scores):
        ledger.update(bytes.fromhex(pair[0].decode()) + bytes.fromhex(pair[1].decode()) + struct.pack("<ff", s1, s2))
    for queue in queues:
        for row, shift, rank in queue:
            ledger.update(bytes.fromhex(ids[row].decode()) + struct.pack("<ii", shift, rank))
    prediction_seal = ledger.hexdigest()

    # Read the held-out references only after scoring and sealing both queues.
    with checked("holdout_refs.csv", manifest).open(encoding="utf-8", newline="") as stream:
        refs = {(row["first_id"].encode(), row["second_id"].encode()): row["family"]
                for row in csv.DictReader(stream)}
    candidate_keys = [tuple(key) for key in keys]
    candidate_set = set(candidate_keys)
    target = np.array([key in refs for key in candidate_keys], dtype=int)
    comparisons, families = [], []
    for arm, score, queue in zip(config["arms"], scores, queues):
        found = {candidate_keys[row] for row, _, _ in queue} & refs.keys()
        comparisons.append(dict(arm=arm, incident_prefixes=len(refs), available_exact_prefixes=int(target.sum()),
            candidates=len(keys), candidate_ap=round(float(average_precision_score(target, score)), 8),
            budget_per_8h=budget, shifts=len(shifts), reviewed=len(queue), exact_prefix_hits=len(found),
            prefix_recall=round(len(found) / len(refs), 8)))
        for family in config["evaluation_families"]:
            group = {k for k, name in refs.items() if family == name}
            families.append(dict(arm=arm, family=family, references=len(group),
                                 available=len(group & candidate_set), reviewed_hits=len(group & found)))
    receipt = {
        "prediction_and_queue_before_target_join_sha256": prediction_seal,
        "prediction_sha256": [digest(np.asarray(s, dtype="<f4").tobytes()) for s in scores],
        "serialized_heads_sha256": [digest(h.get_booster().save_raw(raw_format="ubj")) for h in heads],
        "training_candidates": len(labels), "training_positive_candidates": int(labels.sum()),
        "candidate_prevalence": float(target.mean()),
    }
    if receipt != json.loads(checked("expected/verification.json", manifest).read_bytes()):
        raise ValueError("Prediction, fitted-head or queue digest differs from registered run")
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out / "comparison.csv", comparisons)
    write_csv(out / "family_counts.csv", families)
    for name in ("comparison.csv", "family_counts.csv"):
        if (out / name).read_bytes() != checked(f"expected/{name}", manifest).read_bytes():
            raise ValueError(f"Recomputed results do not match expected/{name}")
    (out / "verification.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Verified both synthetic prefix heads, scores and queues in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("verified-run"))
    run(parser.parse_args().out)
