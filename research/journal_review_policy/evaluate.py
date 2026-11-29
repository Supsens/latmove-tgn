"""Re-score sealed queues against independently verified receipts. No capture or fitting."""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from scripts.observed_auth_capture import verify

EVIDENCE = ROOT / "delivery/observed-edition/evidence"
if not EVIDENCE.is_dir():
    EVIDENCE = ROOT / "evidence"
STUDY = EVIDENCE / "study-confirm"
CAPTURE = EVIDENCE / "capture-confirm"
BUDGET = 5


def read_csv(name):
    with (STUDY / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


def pair(row):
    return row["first_event_id"], row["terminal_event_id"]


def order(row):
    score = float(row["model_score"] if row["arm"] == "calibrated" else row["frozen_score"])
    tail = (-score, row["candidate_id"])
    if row["arm"] == "agreement":
        return (-int(row["account_equal"]), int(row["gap_ns"]), *tail)
    return tail


def select(rows, cap):
    counts = Counter()
    result = []
    for row in rows:
        route = tuple(row[name] for name in ("source_host", "relay_host", "destination_host"))
        if counts[route] < cap:
            counts[route] += 1
            result.append(pair(row))
        if len(result) == BUDGET:
            break
    assert len(set(result)) == BUDGET
    return result, len(counts)


def comparison(before, after):
    delta = sorted(b - a for a, b in zip(before, after, strict=True))
    n = len(delta)
    wins = sum(d > 0 for d in delta)
    losses = sum(d < 0 for d in delta)
    discordant = wins + losses
    p = min(1, 2 * sum(comb(discordant, k) for k in range(min(wins, losses) + 1)) / 2**discordant)
    assert n == 12
    return dict(net=sum(delta), wins=wins, ties=n-discordant, losses=losses,
                sign_p_two_sided=p, median_difference=(delta[5]+delta[6])/2,
                median_ci_96_14=[delta[2], delta[9]])


def main():
    seal = json.loads((STUDY / "seal.json").read_text())
    for path, key in [(CAPTURE / "passive.jsonl", "events"), (STUDY / "candidates.csv", "candidates"),
                      (STUDY / "queues.csv", "queues")]:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == seal[key + "_sha256"]
    targets = defaultdict(set)
    for row in verify(CAPTURE):
        targets[row["block_id"]].add((row["first_event_id"], row["second_event_id"]))
    sealed = defaultdict(list)
    for row in read_csv("queues.csv"):
        if int(row["rank"]) <= BUDGET:
            sealed[int(row["block_id"]), row["arm"]].append((int(row["rank"]), pair(row)))
    groups = defaultdict(list)
    for row in read_csv("candidates.csv"):
        groups[int(row["block_id"]), row["arm"]].append(row)
    archived = {(int(r["block_id"]), r["arm"]): int(r["hits"]) for r in read_csv("blocks.csv")
                if int(r["budget"]) == BUDGET}
    report = {}
    hit_vectors = {}
    block_ids = sorted(targets)
    assert len(block_ids) == 12 and all(len(targets[b]) == 32 for b in block_ids)
    for arm in [*seal["arms"], "shortest_gap"]:
        source_arm = "native" if arm == "shortest_gap" else arm
        per_cap = {}
        for cap in [1, 2, BUDGET]:
            hits, routes = [], []
            for block in block_ids:
                candidates = groups[block, source_arm]
                if arm == "shortest_gap":
                    rows = sorted(candidates, key=lambda r: (int(r["gap_ns"]), r["candidate_id"]))
                else:
                    rows = sorted(candidates, key=order)
                chosen, coverage = select(rows, cap)
                score = len(targets[block].intersection(chosen))
                if cap == 1 and arm in seal["arms"]:
                    assert chosen == [p for _, p in sorted(sealed[block, arm])]
                    assert score == archived[block, arm]
                hits.append(score)
                routes.append(coverage)
            hit_vectors[arm, cap] = hits
            per_cap[cap] = dict(hits=sum(hits), block_hits=hits, reviews=len(hits)*BUDGET,
                                distinct_routes_summed_across_blocks=sum(routes))
            if cap > 1:
                per_cap[cap]["vs_cap_one"] = comparison(hit_vectors[arm, 1], hits)
        report[arm] = per_cap
    output = dict(block_ids=block_ids, policies=report,
                  calibrated_vs_shortest_gap_cap_one=comparison(hit_vectors["shortest_gap", 1], hit_vectors["calibrated", 1]),
                  calibrated_vs_native_cap_one=comparison(hit_vectors["native", 1], hit_vectors["calibrated", 1]))
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()

