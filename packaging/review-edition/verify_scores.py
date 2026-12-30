"""Recompute the published queue results and candidate AP using only Python."""

import csv
import hashlib
import json
import math
import struct
from collections import defaultdict
from itertools import groupby
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ARMS = ("path_xgb", "path_xgb_plus_frozen_tgnn")


def read_rows(root, name):
    with (root / name).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def average_precision(ordered, score_key, truth):
    """Apply each distinct score threshold to all tied proposals together."""
    positive_candidates = sum(r["pair"] in truth for r in ordered)
    if not positive_candidates:
        return 0.0
    seen = hits = 0
    area = 0.0
    for _, tied in groupby(ordered, key=lambda r: r[score_key]):
        group = list(tied)
        extra = sum(r["pair"] in truth for r in group)
        hits += extra
        seen += len(group)
        area += (extra / positive_candidates) * (hits / seen)
    return area


def rank(rows, score):
    ordered = sorted(rows, key=lambda r: (-r[score], r["candidate_id"]))
    unique = defaultdict(dict)
    for row in ordered:
        unique[row["shift"]].setdefault(row["route_id"], row)
    return ordered, {shift: list(reps.values()) for shift, reps in unique.items()}


def check_fields(published, actual):
    for field, count in actual.items():
        if int(published[field]) != count:
            raise ValueError(f"Seed {published['seed']}, budget {published['budget']}, {field}: "
                             f"published {published[field]}, recomputed {count}")


def verify(root=ROOT):
    receipt = json.loads((root / "replication_receipt.json").read_bytes())
    for name, key in [("prefix_budgets.csv", "output_sha256"),
                      ("paired_prefix_diagnostics.csv", "posthoc_diagnostics_sha256")]:
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != receipt[key]:
            raise ValueError(f"Published table fingerprint changed: {name}")
    primary = {(int(r["seed"]), r["arm"], int(r["budget"])): r for r in read_rows(root, "prefix_budgets.csv")}
    paired = {(int(r["seed"]), int(r["budget"])): r for r in read_rows(root, "paired_prefix_diagnostics.csv")}
    primary_cells, paired_cells = set(), set()
    for run in receipt["runs"]:
        seed = run["seed"]
        rows = read_rows(root, f"inputs/{seed}-scores.csv")
        for row in rows:
            row["pair"] = (row["first_id"], row["second_id"])
            row["shift"] = int(row["shift"])
            for score in ("tree_score", "graph_score"):
                row[score] = float(row[score])
                if not math.isfinite(row[score]):
                    raise ValueError("Nonfinite score")
        if len({r["candidate_id"] for r in rows}) != len(rows):
            raise ValueError(f"Duplicate candidate ID for seed {seed}")
        output = [rank(rows, k) for k in ("tree_score", "graph_score")]
        # Verify the sealed identities and scores at both published checkpoints.
        ledger = hashlib.sha256()
        for row in rows:
            ledger.update(bytes.fromhex(row["first_id"]) + bytes.fromhex(row["second_id"]) +
                          struct.pack("<ff", row["tree_score"], row["graph_score"]))
        for budget, expected in run["prejoin_score_and_queue_sha256"].items():
            candidate_seal = ledger.copy()
            for _, shifts in output:
                for shift, queue in sorted(shifts.items()):
                    for place, row in enumerate(queue[:int(budget)], 1):
                        candidate_seal.update(bytes.fromhex(row["candidate_id"]) + struct.pack("<ii", shift, place))
            if candidate_seal.hexdigest() != expected:
                raise ValueError(f"Seed {seed}, budget {budget}: queue fingerprint changed")
        references = read_rows(root, f"inputs/{seed}-references.csv")
        truth = {(r["first_id"], r["second_id"]) for r in references}
        if len(truth) != len(references):
            raise ValueError(f"Duplicate reference in seed {seed}")
        available = truth.intersection(r["pair"] for r in rows)
        scores = ("tree_score", "graph_score")
        aps = [average_precision(ordered, score, truth) for score, (ordered, _) in zip(scores, output)]
        for budget in receipt["budgets"]:
            both = []
            diagnostics = {"references": len(truth), "available": len(available)}
            for idx, (_, shifts) in enumerate(output):
                name = ("tree", "graph")[idx]
                reps = [r for queue in shifts.values() for r in queue]
                reviewed = [r for queue in shifts.values() for r in queue[:budget]]
                kept_refs = truth.intersection(r["pair"] for r in reps)
                hits = truth.intersection(r["pair"] for r in reviewed)
                cell = (seed, ARMS[idx], budget)
                expected = primary[cell]
                check_fields(expected, dict(reviewed=len(reviewed), hits=len(hits), references=len(truth),
                                            candidates=len(rows), available=len(available),
                                            ranked_routes=len(reps), shifts=len(shifts)))
                if round(aps[idx], 8) != float(expected["candidate_ap"]):
                    raise ValueError(f"Seed {seed}, {ARMS[idx]}: candidate AP changed")
                primary_cells.add(cell)
                diagnostics[name+"_exact_representatives"] = len(kept_refs)
                diagnostics[name+"_dedup_losses"] = len(available - kept_refs)
                diagnostics[name+"_below_budget"] = len(kept_refs - hits)
                both.append(hits)
            tree, graph = both
            diagnostics.update(common_hits=len(tree & graph), tree_only_hits=len(tree - graph),
                               graph_only_hits=len(graph - tree), neither_hits=len(truth - (tree | graph)))
            check_fields(paired[seed, budget], diagnostics)
            paired_cells.add((seed, budget))
    if primary_cells != set(primary) or paired_cells != set(paired):
        raise ValueError("Published table contains unverified cells")
    print(f"Verified {len(primary_cells)} model/budget rows and {len(paired_cells)} paired comparisons.")
    print("Candidate AP, scores and queues, recovery counts and exact prefix overlap agree.")


if __name__ == "__main__":
    verify()
