"""Independent reconstruction using the portable replication verifier and standard library."""

import argparse
import base64
import csv
import gzip
import hashlib
import itertools
import json
import math
import struct
import sys
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "atlas_replication"
sys.path.insert(0, str(HERE.parent))
from atlas_replication import verify as replay  # noqa: E402

PLAN = "a1a74938830331124baa3d5df978eabd06c61ed5adc6f99d2399b6480af64326"
PIN = "c0b51390e5307afcc1b197e911d47758dbba413fe1d17626ff9b860b99de716b"
N = 30**4
METHODS = ("linkage_tgn", "linkage")
STEPS = ("full", "credit", "filter", "refresh", "sparse")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def match(row, values):
    for key, val in values.items():
        if isinstance(val, float):
            check(math.isclose(float(row[key]), val, rel_tol=0, abs_tol=1e-12), key)
        else:
            check(row[key] == str(val), key)


def csv_index(file, columns):
    opener = gzip.open if file.suffix == ".gz" else open
    with opener(file, "rt", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    index = {tuple(r[k] for k in columns.split()): r for r in rows}
    check(len(index) == len(rows), "Duplicate record")
    return index


def exact(counts, size=30):
    """Disjoint family-hit subsets, weighted by the number of assignments."""
    result = [0] * (len(counts) + 1)
    for status in itertools.product((0, 1), repeat=len(counts)):
        result[sum(status)] += math.prod(
            c if h else size - c for c, h in zip(counts, status, strict=True)
        )
    return result


def sharp(groups, cap):
    """Enumerate count prefixes. Take the largest feasible last count for both objectives."""
    costs = [list(itertools.accumulate(sorted(g), initial=0)) for g in groups]
    size = len(costs[0]) - 1
    total = 0
    miss = size ** len(costs)
    for counts in itertools.product(range(size + 1), repeat=len(costs) - 1):
        room = cap - sum(costs[i][c] for i, c in enumerate(counts))
        if room < 0:
            continue
        last = bisect_right(costs[-1], room) - 1
        total = max(total, sum(counts) + last)
        miss = min(miss, (size - last) * math.prod(size - c for c in counts))
    return total, miss


def limits(row, costs, budget):
    groups = costs if budget == 80 else [[1] * 30] * 4
    best, miss = sharp(groups, budget) if budget == 80 else (20, 30**3 * 10)
    match(
        row,
        dict(
            best_references=best,
            least_zero_assignments=miss,
            best_mean=best / 30,
            best_any=1 - miss / N,
        ),
    )
    for key in ("mean_witness", "any_witness"):
        vector = list(map(int, row[key].split()))
        check(len(vector) == 4 and all(0 <= n <= 30 for n in vector), "Witness counts")
        cost = sum(sum(sorted(g)[:n]) for g, n in zip(groups, vector, strict=True))
        check(cost <= budget, "Witness cost")
        if key == "mean_witness":
            check(sum(vector) == best, "Expectation witness")
        else:
            check(math.prod(30 - c for c in vector) == miss, "Any-hit witness")
    return best, miss


def unpack(events, stored):
    values = struct.unpack(f"<{len(events)}f", base64.b64decode(stored["scores"], validate=True))
    return dict(zip(events, values, strict=True))


def review(queue, budget):
    if budget == 20:
        return queue[:20]
    stop = bisect_right(list(itertools.accumulate(map(len, queue))), 80)
    return queue[:stop]


def reconstruct(row, queues, groups, keep, ceilings):
    outcomes = {}
    budget = int(row["budget"])
    all_refs = set.union(*groups.values())
    for stage in STEPS:
        block = review(queues[stage], budget)
        exact_paths = set(block) & all_refs
        hits = len(exact_paths if stage == "full" else exact_paths & keep)
        usage = (hits, len(block), sum(map(len, block)))
        match(
            row,
            dict(zip([stage + "_" + k for k in ("hits", "reviews", "reads")], usage, strict=True)),
        )
        outcomes[stage] = usage
        if stage == "credit":
            counts = []
            for name, paths in groups.items():
                counts.append(len(exact_paths & paths))
                match(
                    row,
                    {
                        "covered_" + name: counts[-1],
                        "credited_" + name: len(exact_paths & paths & keep),
                    },
                )
            mass = exact(counts)
            match(row, {f"assignments_{i}": n for i, n in enumerate(mass)})
            check(sum(mass) == N and mass[hits] > 0, "Impossible assignment")
            check(sum(counts) <= ceilings[0] and mass[0] >= ceilings[1], "Exceeded sharp bound")
            check(
                sum(i * n for i, n in enumerate(mass)) == sum(counts) * 30**3,
                "Expectation identity",
            )
    return outcomes, mass, ceilings


def collect(v, source, records, limits_table):
    history = source["definition"]["histories"][v]
    check(replay.digest(history) == replay.HISTORY[v], "Frozen parameters")
    check(len(source["draws"][v]) == 50, "Study size")
    output = defaultdict(list)
    for j, record in enumerate(source["draws"][v], 1):
        meta, full, sparse = replay.reproduce(v, j, history["offset"])
        check(
            record["draw"] == j and all(record[k] == w for k, w in meta.items()), "Changed suffix"
        )
        a, b = replay.Inventory(full), replay.Inventory(sparse)
        groups = defaultdict(set)
        for path in a.refs:
            groups[full[path[0]].technique].add(path)
        costs = [[len(p) for p in groups[f]] for f in sorted(groups)]
        check([len(g) for g in costs] == [30] * 4, "Family sizes")
        check(all(len(g & b.refs) == 1 for g in groups.values()), "Reference coupling")
        check(
            len(b.refs) == 4
            and set(b.ordered) == {p for p in a.ordered if set(p) <= sparse.keys()},
            "Proposal restriction",
        )
        caps = {k: limits(limits_table.pop((v, str(j), str(k))), costs, k) for k in (20, 80)}
        for seed in replay.SEEDS:
            pair = history["fits"][seed]["models"]
            old, refreshed = (record[d]["seeds"][seed] for d in ("full", "sparse"))
            orig = unpack(full, old)
            start = a.ranked(orig, pair)
            midway = b.ranked({i: orig[i] for i in sparse}, pair)
            end = b.ranked(unpack(sparse, refreshed), pair)
            check(midway["linkage"] == end["linkage"], "Effect of unused feature")
            for name in METHODS:
                q = start[name]
                check(replay.digest(q) == old["orders"][name], "Initial ranking")
                check(replay.digest(end[name]) == refreshed["orders"][name], "Sparse ranking")
                subset = [p for p in q if all(i in sparse for i in p)]
                queues = dict(
                    full=q, credit=q, filter=subset, refresh=midway[name], sparse=end[name]
                )
                for k in (20, 80):
                    row = records.pop((v, str(j), seed, name, str(k)))
                    output[name, k].append(reconstruct(row, queues, groups, b.refs, caps[k]))
    return output


def check_tables(v, data, summary, assignment):
    for (name, budget), runs in data.items():
        prefix = (v, name, str(budget))
        check(len(runs) == 150, "Missing fit")
        previous = None
        for stage in STEPS:
            outcomes = [o[stage] for o, _, _ in runs]
            hits, slots, reads = zip(*outcomes, strict=True)
            mean = sum(hits) / 150
            match(
                summary.pop((*prefix, stage)),
                dict(
                    draws=50,
                    mean=mean,
                    zero=hits.count(0) / 150,
                    recall=mean / (120 if stage == "full" else 4),
                    zero_runs=hits.count(0),
                    reviews=sum(slots) / 150,
                    reads=sum(reads) / 150,
                    delta="" if previous is None else mean - previous,
                ),
            )
            previous = mean
        prob = [sum(m[i] for _, m, _ in runs) / (N * 150) for i in range(5)]
        expected = sum(o["full"][0] for o, _, _ in runs) / 4500
        match(
            assignment.pop(prefix),
            dict(
                draws=50,
                expected=expected,
                recall=expected / 4,
                any_hit=1 - prob[0],
                **{f"p{i}": value for i, value in enumerate(prob)},
                best_mean=sum(cap[0] for _, _, cap in runs) / 4500,
                best_any=1 - sum(cap[1] for _, _, cap in runs) / (N * 150),
            ),
        )


def verify(out):
    receipt = json.loads((out / "receipt.json").read_bytes())
    check(receipt["protocol"] == digest(HERE / "PROTOCOL.md") == PLAN, "Design")
    check(receipt["source"] == digest(HERE / "analyze.py"), "Analysis source")
    check(receipt["generator"] == digest(ROOT / "generation.py"), "Generator")
    files = {"fits.csv.gz", "bounds.csv", "assignment.csv", "stages.csv"}
    check(receipt["outputs"] == {k: digest(out / k) for k in files}, "Output hashes")
    parent = ROOT / "results"
    check(receipt["replication"] == digest(parent / "receipt.json") == PIN, "Replication source")
    outputs = json.loads((parent / "receipt.json").read_bytes())["outputs"]
    check(outputs["ledger.json.gz"] == digest(parent / "ledger.json.gz"), "Original ledger")
    source = json.loads(gzip.decompress((parent / "ledger.json.gz").read_bytes()))
    records = csv_index(out / "fits.csv.gz", "fixture draw seed method budget")
    bounds = csv_index(out / "bounds.csv", "fixture draw budget")
    summary = csv_index(out / "stages.csv", "fixture method budget stage")
    assignment = csv_index(out / "assignment.csv", "fixture method budget")
    for v in ("v1", "v2"):
        data = collect(v, source, records, bounds)
        check_tables(v, data, summary, assignment)
        print(v, "50 futures verified", flush=True)
    check(not (records or bounds or summary or assignment), "Extra output")
    print("Verified 1,200 conditional laws, 200 sharp bounds and all five stages.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=HERE / "results")
    verify(p.parse_args().folder)
