"""Run the fixed benign service workload; seal its passive rankings before receipt evaluation."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from scripts import observed_auth_capture as capture
from scripts import observed_auth_replay as replay
from scripts import observed_path_fit as model

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROTOCOL = HERE / "protocol.json"


def batches(protocol):
    for cycle, order in enumerate(protocol["orders"]):
        for position, cell in enumerate(order):
            routes, pace = protocol["cells"][cell]
            yield cycle, position, routes, pace, protocol["seeds"][cycle]


def index(batch, block, size):
    return batch * size + block


def run(work, output):
    protocol = json.loads(PROTOCOL.read_bytes())
    size, budget = protocol["blocks_per_batch"], protocol["slots_per_block"]
    work.mkdir(parents=True, exist_ok=False)
    pinned = [PROTOCOL, Path(__file__), Path(capture.__file__), Path(replay.__file__), Path(model.__file__), model.MODEL]
    seal = {p.resolve().relative_to(ROOT).as_posix(): replay.sha(p) for p in pinned}
    if replay.sha(model.MODEL) != model.MODEL_SHA:
        raise ValueError("model differs from the published fit")
    replay.write_json(work/"design-seal.json", seal)
    manifests, groups = {}, {}
    with (work/"passive.jsonl").open("x", encoding="utf8") as passive:
        for batch, (cycle, position, routes, pace, seed) in enumerate(batches(protocol)):
            directory = work / f"batch-{batch:02}"
            capture.capture(directory, block_count=size, seed=seed, pace=pace, route_set=routes)
            manifests[directory.name] = replay.sha(directory/"manifest.json")
            for event in replay.read_jsonl(directory/"passive.jsonl"):
                block = index(batch, event["block_id"], size)
                groups[block] = (routes, pace, cycle, position)
                passive.write(capture.dump(dict(event, block_id=block)) + "\n")
            print(f"Captured batch {batch+1}/16", flush=True)

    ledger = work/"ledger"
    replay.score(work/"passive.jsonl", ledger, calibrated=True)
    # Alternative review ordering uses only the sealed passive candidates.
    extras = defaultdict(list)
    for row in replay.read_csv(ledger/"candidates.csv"):
        if row["arm"] == "calibrated":
            extras[int(row["block_id"])].append(row)
    key = lambda row: (-float(row["model_score"]), row["candidate_id"])
    extra_queue = [dict(row, rank=rank) for block in sorted(extras)
                   for rank, row in enumerate(sorted(extras[block], key=key)[:budget], 1)]
    replay.write_csv(ledger/"all-occurrences.csv", extra_queue[0], extra_queue)
    hashes = {name: replay.sha(ledger/name) for name in ("candidates.csv", "queues.csv", "seal.json", "all-occurrences.csv")}
    replay.write_json(work/"policy-seal.json", hashes)

    truth = defaultdict(set)
    with (work/"references.jsonl").open("x", encoding="utf8") as dest:
        for batch, _ in enumerate(batches(protocol)):
            for ref in capture.verify(work/f"batch-{batch:02}"):
                block = index(batch, ref["block_id"], size)
                dest.write(capture.dump(dict(ref, block_id=block)) + "\n")
                truth[block].add((ref["first_event_id"], ref["second_event_id"]))
    replay.evaluate(work/"passive.jsonl", work/"references.jsonl", ledger)
    arms = ("native", "calibrated", "all-occurrences")
    queues = defaultdict(list)
    for row in replay.read_csv(ledger/"queues.csv"):
        if row["arm"] in arms and int(row["rank"]) <= budget:
            queues[int(row["block_id"]),row["arm"]].append(row)
    for row in extra_queue:
        queues[int(row["block_id"]),"all-occurrences"].append(row)
    totals = defaultdict(Counter)
    rows = []
    for block, (routes, pace, cycle, position) in sorted(groups.items()):
        assert len(truth[block]) == 32
        for arm in arms:
            queue = queues[block, arm]
            hits = [(r["first_event_id"],r["terminal_event_id"]) in truth[block] for r in queue]
            route_count = len({(r["source_host"], r["relay_host"], r["destination_host"]) for r in queue})
            assert len(queue) == budget
            metrics = dict(references=len(truth[block]), reviews=len(queue), hits=sum(hits), routes_reviewed=route_count)
            rows.append(dict(block_id=block, cycle=cycle, position=position, routes=routes, pace=pace, arm=arm, **metrics))
            totals[routes,pace,arm].update(metrics)
    for file, expected in hashes.items():
        assert replay.sha(ledger/file) == expected
    assert all(replay.sha(ROOT / p) == h for p, h in seal.items())
    assert len(groups) == 48 and len(rows) == 144
    output.mkdir(parents=True, exist_ok=False)
    summary = [dict(routes=routes, pace=pace, arm=arm, **total) for (routes,pace,arm),total in sorted(totals.items())]
    replay.write_csv(output/"blocks.csv", rows[0], rows)
    replay.write_csv(output/"comparison.csv", summary[0], summary)
    replay.write_json(output/"provenance.json", dict(design=seal, capture_manifests=manifests,
        scoring=hashes, events=replay.sha(work/"passive.jsonl"), references=replay.sha(work/"references.jsonl"),
        events_per_block=128, blocks=len(groups), comparison=replay.sha(output/"comparison.csv")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.work, args.output)
