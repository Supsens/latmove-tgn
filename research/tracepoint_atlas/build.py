"""Recreate Atlas tables and the offline viewer data from local evidence."""

import argparse
import csv
import hashlib
import json
import platform
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import sklearn
from evidence import HERE, PINS, ROOT, check, development, evaluation, pair, route
from models import ARMS, BUDGETS, CAPS, rank, train
from ties import limits, summarize

CELLS = {
    "holdout": ("Confirmation", "B", "Intermediate"),
    "a-fast": ("A · Fast", "A", "Fast"),
    "b-fast": ("B · Fast", "B", "Fast"),
    "a-slow": ("A · Slow", "A", "Slow"),
    "b-slow": ("B · Slow", "B", "Slow"),
}


def write_table(out, name, rows):
    with (out / name).open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(out, name, data, compact=False):
    formatting = dict(separators=(",", ":")) if compact else dict(indent=2)
    text = json.dumps(data, allow_nan=False, **formatting)
    (out / name).write_text(text + "\n", encoding="utf8", newline="\n")


def evidence_event(event, receipt):
    return {
        "id": event["event_id"],
        "time": str(event["timestamp_ns"]),
        "from": event["source_host"],
        "to": event["destination_host"],
        "principal": event["principal"],
        "auth": event["authentication_type"],
        "outcome": event["outcome"],
        "tx": receipt["transaction_id"],
        "request": receipt["request_id"],
        "step": receipt["ordinal"],
        "operation": receipt["operation"],
        "started": str(receipt["started_ns"]),
        "completed": str(receipt["completed_ns"]),
        "status": receipt["status"],
    }


def evidence_block(block, scores, queues, targets):
    # Export all truth pairs plus the union of all visible queue prefixes.
    chosen = set(targets)
    ranks = {}
    for key, ids in queues.items():
        chosen.update(ids[: max(BUDGETS)])
        ranks[key] = {idx: j for j, idx in enumerate(ids, 1)}
    index = {e["event_id"]: j for j, e in enumerate(block.events)}
    events = [evidence_event(e, block.receipts[e["event_id"]]) for e in block.events]
    pairs = []
    for i in sorted(chosen):
        r = block.candidates[i]
        a, b = (index[k] for k in pair(r))
        check((events[a]["tx"] == events[b]["tx"]) == (i in targets), "Conflicting receipts")
        pairs.append(
            dict(
                id=r["candidate_id"],
                a=a,
                b=b,
                gapNs=int(r["gap_ns"]),
                truth=i in targets,
                scores={arm: scores[arm][i] for arm in ARMS},
                ranks={arm: [ranks[arm, cap].get(i) for cap in CAPS] for arm in ARMS},
            )
        )
    return dict(
        id=block.id, cycle=block.cycle, candidates=len(block.candidates), events=events, pairs=pairs
    )


def describe(block, chosen, targets, represented, ceiling):
    candidates = block.candidates
    hits = set(chosen) & targets
    same = sum(int(candidates[i]["account_equal"]) for i in hits)
    # A nonmatch either splices two workflows or contains at least one singleton.
    errors = Counter()
    for i in set(chosen) - hits:
        singles = sum(block.receipts[e]["operation"] == "single" for e in pair(candidates[i]))
        errors[singles] += 1
    return dict(
        candidates=len(candidates),
        refs=len(block.truth),
        generated=len(targets),
        represented=represented,
        reviews=len(chosen),
        hits=len(hits),
        routes=len({route(candidates[i]) for i in chosen}),
        same=same,
        changed=len(hits) - same,
        mixedWorkflows=errors[0],
        oneSingle=errors[1],
        twoSingles=errors[2],
        ceiling=min(len(chosen), ceiling),
    )


def contrast(a, b, truth):
    """Effect of substituting a for b in the same block at the same workload."""
    both = a & b
    delta = len(a & truth) - len(b & truth)
    return dict(
        overlap=len(both),
        common_hits=len(both & truth),
        a_only=len((a - b) & truth),
        b_only=len((b - a) & truth),
        delta=delta,
        wins=int(delta > 0),
        ties=int(delta == 0),
        losses=int(delta < 0),
    )


def analyse(blocks, published, local, lookup):
    arms = [
        dict(id=a, label=label, direction="asc" if a == "gap" else "desc")
        for a, label in ARMS.items()
    ]
    captures = {
        name: dict(id=name, label=label, routes=routes, pace=pace, blocks=[], curves=[])
        for name, (label, routes, pace) in CELLS.items()
    }
    summary, paired, cycles = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    sensitivity = defaultdict(Counter)
    rows = []
    for b in blocks:
        scores, queues = rank(b.events, b.candidates, published, local, lookup, b.sealed)
        targets = {i for i, row in enumerate(b.candidates) if pair(row) in b.truth}
        check(len(targets) == len(b.truth), "These inventories formerly had complete recall")
        eligible_routes = len({route(b.candidates[i]) for i in targets})
        check(eligible_routes == 8, "Unexpected distinct reference routes")
        capture = captures[b.capture]
        capture["blocks"].append(evidence_block(b, scores, queues, targets))
        groups = [b.capture] if b.cycle is None else [b.capture, "replication"]
        for arm in ARMS:
            bounds = limits(b.candidates, queues[arm, 0], scores[arm], targets)
            for group in groups:
                sensitivity[group, arm].update(bounds)
        for (arm, cap), queue in queues.items():
            represented = len(targets.intersection(queue))
            for k in BUDGETS:
                prefix = queue[:k]
                check(len(prefix) == k, "An arm cannot fill its budget")
                counts = describe(
                    b, prefix, targets, represented, eligible_routes if cap == 1 else len(targets)
                )
                rows.append(
                    dict(
                        capture=b.capture,
                        block=b.id,
                        cycle=b.cycle,
                        arm=arm,
                        cap=cap,
                        k=k,
                        **counts,
                    )
                )
                for group in groups:
                    summary[group, arm, cap, k].update(counts)
                if b.cycle is not None:
                    cycles[b.cycle, arm, cap, k].update(counts)
                contrasts = []
                if arm == "fitted":
                    contrasts.extend((other, cap) for other in ARMS if other != arm)
                if cap == 0:
                    contrasts.append((arm, 1))
                for other, other_cap in contrasts:
                    result = contrast(set(prefix), set(queues[other, other_cap][:k]), targets)
                    for group in groups:
                        paired[group, arm, cap, other, other_cap, k].update(result)
    curves = []
    for (group, arm, cap, k), counter in summary.items():
        row = dict(arm=arm, cap=cap, k=k, **counter)
        curves.append(dict(capture=group, **row))
        if group in captures:
            captures[group]["curves"].append(row)
    pairs = [
        dict(capture=group, a=a, cap_a=ca, b=b, cap_b=cb, k=k, **counts)
        for (group, a, ca, b, cb, k), counts in paired.items()
    ]
    by_cycle = [
        dict(cycle=cycle, arm=arm, cap=cap, k=k, **counts)
        for (cycle, arm, cap, k), counts in cycles.items()
    ]
    atlas = dict(budgets=BUDGETS, caps=CAPS, arms=arms, captures=list(captures.values()))
    return atlas, rows, curves, pairs, by_cycle, summarize(sensitivity)


def build(out, rpc):
    dev, sha, published = development()
    local, lookup = train(dev, published)
    blocks = evaluation(sha, dev)
    atlas, rows, curves, pairs, cycles, ties = analyse(blocks, published, local, lookup)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out, "local-model.json", local)
    write_table(out, "timing.csv", lookup)
    write_json(out, "atlas.json", atlas, compact=True)
    write_table(out, "blocks.csv", rows)
    write_table(out, "curves.csv", curves)
    write_table(out, "paired.csv", pairs)
    write_table(out, "cycles.csv", cycles)
    files = [
        "local-model.json",
        "timing.csv",
        "atlas.json",
        "blocks.csv",
        "curves.csv",
        "paired.csv",
        "cycles.csv",
        "ties.csv",
    ]
    if rpc:
        from transfer import evaluate_rpc

        totals, per_block, rpc_ties = evaluate_rpc(published, local, lookup)
        ties.extend(rpc_ties)
        write_table(out, "transfer.csv", totals)
        write_table(out, "transfer_blocks.csv", per_block)
        files.extend(["transfer.csv", "transfer_blocks.csv"])
    write_table(out, "ties.csv", ties)
    summary = dict(
        environment=dict(
            python=platform.python_version(), numpy=np.__version__, sklearn=sklearn.__version__
        ),
        inputs={path.relative_to(ROOT).as_posix(): digest for path, digest in PINS.items()},
        sha256={name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in files},
        at_five=[r for r in curves if r["k"] == 5 and r["capture"] in ("holdout", "replication")],
    )
    write_json(out, "summary.json", summary)
    print(f"Verified {len(blocks)} laboratory blocks and wrote {len(files) + 1} files in {out}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--laboratory-only", action="store_true", help="Skip public RPC checks")
    args = parser.parse_args()
    build(args.out, not args.laboratory_only)
