"""Independent, standard-library audit of selection, memory occupancy and paired ranks."""

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import math
import random
import struct
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import accumulate, pairwise
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
LOCK = "7a16f2fde78237a48de879fed2077e7587deca51ec8ee1742552a474446ec099"
FIRST = 200650
TOTAL = 450700
FILES = {
    "runs.csv",
    "history.csv",
    "support.csv",
    "schedule.csv",
    "ages.csv",
    "summary.json",
    "ledger.json.gz",
    "tags.csv.gz",
}
RULES = {"42": 0.7447295784950256, "43": 0.5411739945411682, "44": 0.6024258136749268}
# Digest of each chronological little-endian float32 vector from the frozen test parquet.
ARCHIVED = {
    42: "cb3961f1d18b2d88d4994253d26a654c7a472821a180d2572b780bdcfa7f3225",
    43: "bd99cd81a2c528a18a3ab4f4af512d6cf378b16615d677509093a4d35a5fbf59",
    44: "e640d8122f51f3cc2cfc9cd7b2bef2b5f8410fc3d4a7d9cc43d075ae55b472ca",
}
DISTINCT = {"train": (4, 278), "validation": (2, 31), "test": (2, 39)}


def check(ok, reason):
    if not ok:
        raise ValueError(f"Evidence mismatch in {reason}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(encoded):
    data = base64.b64decode(encoded, validate=True)
    check(len(data) == (TOTAL + 7) // 8, "bitmap length")
    bits = f"{int.from_bytes(data, 'big'):0{len(data) * 8}b}"
    check("1" not in bits[TOTAL:], "bitmap padding")
    return bits[:TOTAL]


def compare(actual, expected, detail):
    check(actual.keys() == expected.keys(), detail + " columns")
    for key, value in expected.items():
        if isinstance(value, float):
            check(
                math.isclose(float(actual[key]), value, rel_tol=1e-12, abs_tol=1e-15),
                detail + " " + key,
            )
        else:
            check(str(actual[key]) == str(value), detail + " " + key)


def table(folder, name, fields):
    data = (folder / name).read_bytes()
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    result = {}
    for row in csv.DictReader(io.StringIO(data.decode())):
        key = tuple(row[f] for f in fields.split())
        check(key not in result, f"duplicate {name}")
        result[key] = row
    return result


def selection(folder, plan, proof):
    """Rebuild both placebo series from eligibility bits and stratum boundaries."""
    support = table(folder, "support.csv", "split group")
    audit = table(folder, "schedule.csv", "arm draw split")
    labels, pattern, src, dst = (
        unpack(proof[name]) for name in ("labels", "pattern", "sources", "destinations")
    )
    tags = {i for i, bit in enumerate(labels) if bit == "1"}
    check(all(pattern[i] == src[i] == dst[i] == "1" for i in tags), "tag profile")
    schemes = {(arm, 0): set() for arm in plan["fixed_arms"]}
    for arm in plan["placebos"]:
        for draw in range(1, plan["draws"] + 1):
            schemes[arm, draw] = set()
    lo = 0
    segments = iter(proof["strata"])
    for split, size, positives in plan["splits"]:
        hi = lo + size
        tagged = sorted(i for i in tags if lo <= i < hi)
        check(len(tagged) == positives, f"{split} count")
        background = [i for i in range(lo, hi) if i not in tags]
        same = [i for i in background if pattern[i] == "1"]
        ns, nd = DISTINCT[split]
        for name, inds in (("tagged", tagged), ("untagged", background), ("same_class", same)):
            compare(
                support.pop((split, name)),
                dict(
                    split=split,
                    group=name,
                    rows=len(inds),
                    source_overlap=sum(src[i] == "1" for i in inds),
                    destination_overlap=sum(dst[i] == "1" for i in inds),
                    tagged_sources=ns,
                    tagged_destinations=nd,
                ),
                "eligibility",
            )
        buckets = []
        cursor, previous = lo, -1
        while cursor < hi:
            section, shift, first, stop, k, possible = next(segments)
            check(
                section == split and previous < shift and first == cursor < stop <= hi,
                "stratum partition",
            )
            pool = same[bisect_left(same, first) : bisect_left(same, stop)]
            check(
                k == labels.count("1", first, stop) and k <= possible == len(pool),
                "stratum support",
            )
            buckets.append((shift, pool, k))
            cursor, previous = stop, shift
        for (arm, draw), deleted in schemes.items():
            if not draw:
                chosen = tagged if split in plan["fixed_arms"][arm] else []
            else:
                chosen = []
                groups = [("all", background, positives)] if arm == "uniform" else buckets
                for stratum, eligible, count in groups:
                    key = f"atlas-retention/{arm}/{draw}/{split}/{stratum}"
                    # Sampling the sorted population directly gives the same positions as
                    # replay's call on a range of indices into that population.
                    chosen.extend(random.Random(key).sample(eligible, count))
                check(len(set(chosen)) == positives and tags.isdisjoint(chosen), "placebo")
            deleted.update(chosen)
            mask = bytearray((size + 7) // 8)
            for i in chosen:
                byte, bit = divmod(i - lo, 8)
                mask[byte] |= 128 >> bit
            compare(
                audit.pop((arm, str(draw), split)),
                dict(
                    arm=arm,
                    draw=draw,
                    split=split,
                    deleted=len(chosen),
                    tagged=len(tags.intersection(chosen)),
                    same_class=sum(pattern[i] == "1" for i in chosen),
                    source_overlap=sum(src[i] == "1" for i in chosen),
                    destination_overlap=sum(dst[i] == "1" for i in chosen),
                    mask_sha256=sha(mask),
                ),
                "deletion schedule",
            )
        lo = hi
    check(
        not audit and not support and next(segments, None) is None and lo == TOTAL,
        "selection inventory",
    )
    return tags, schemes


def earlier(proof, tags, schemes):
    """Check the same-second boundary and the extent of the released message lists."""
    union = set.union(*schemes.values())
    starts = unpack(proof["clock"])
    check(starts[0] == starts[100598] == starts[FIRST] == "1", "time boundaries")
    clock = list(accumulate(c == "1" for c in starts))
    queries = {}
    for k, sides in proof["queries"].items():
        i = int(k)
        check(0 <= i < TOTAL - FIRST and len(sides) == 2 and i not in queries, "query ID")
        check(any(p in union for side in sides for p in side[:4]), "unaffected sparse row")
        for side in sides:
            check(
                len(side) == len(set(side)) and all(0 <= p < i + FIRST for p in side),
                "prior indices",
            )
            check(all(clock[p] < clock[i + FIRST] for p in side), "same-second or future message")
            check(
                all(clock[a] >= clock[b] for a, b in pairwise(side)),
                "prior order",
            )
            check(sum(p not in union for p in side[:-1]) < 4, "candidate extent")
        if i + FIRST in tags:
            known = proof["ages"][k]
            check(
                set(known) == {str(p) for side in sides for p in side if p in tags}, "age inventory"
            )
            check(all(type(v) is int and v > 0 for v in known.values()), "age values")
        queries[i] = sides
    check(set(proof["ages"]) == {str(i) for i in queries if i + FIRST in tags}, "age keys")
    return queries


def memory(proof, queries, tags, removed):
    """Read the four newest surviving messages for each potentially affected row."""
    categories = ("untagged", "tagged")
    totals = {}
    for category in categories:
        fixed = proof["untouched"][category]
        check(len(fixed) == 25 and all(type(c) is int and c >= 0 for c in fixed), "slot histogram")
        totals[category] = Counter(
            targets=sum(fixed),
            source_slots=sum((i // 5) * c for i, c in enumerate(fixed)),
            destination_slots=sum((i % 5) * c for i, c in enumerate(fixed)),
        )
    impacted = set()
    ages = [[], []]
    for i, sides in queries.items():
        tag = i + FIRST in tags
        tally = totals[categories[int(tag)]]
        tally["targets"] += 1
        seen, active, edits = set(), 0, 0
        for side, name in enumerate(("source", "destination")):
            eligible = [p for p in sides[side] if p not in removed][:4]
            found = tags.intersection(eligible)
            changed = eligible != sides[side][:4]
            tally[name + "_slots"] += len(eligible)
            tally[name + "_tag_slots"] += len(found)
            tally["prior_" + name] += bool(found)
            tally["changed_" + name] += changed
            seen.update(found)
            active += bool(found)
            edits += changed
            if tag:
                ages[side].extend(proof["ages"][str(i)][str(p)] for p in found)
        tally["prior_both"] += active == 2
        tally["prior_any"] += bool(seen)
        tally["prior_pretest"] += any(p < FIRST for p in seen)
        tally["prior_test"] += any(p >= FIRST for p in seen)
        tally["changed_any"] += edits > 0
        if edits:
            impacted.add(i)
    check(totals["tagged"]["targets"] == 50 and totals["untagged"]["targets"] == 250000, "coverage")
    return totals, impacted, ages


def rank_changes(reference, old_values, new_values, still_tagged):
    """Count rank moves of unchanged, untagged rows using intervals of constant change.

    At score x the last tied rank shifts by count(new >= x) minus count(old >= x)
    over just the rescored rows. This is constant on intervals (a, b] between
    consecutive old/new patch values. Exclude patches and unchanged tags.
    """
    better = worse = 0
    prev_total = prev_old = prev_tag = 0
    for x in sorted(set(old_values) | set(new_values)):
        total = bisect_right(reference, x)
        old = bisect_right(old_values, x)
        tag = bisect_right(still_tagged, x)
        count = (total - prev_total) - (old - prev_old) - (tag - prev_tag)
        check(count >= 0, "rank interval")
        delta = bisect_left(old_values, x) - bisect_left(new_values, x)
        if delta > 0:
            worse += count
        elif delta < 0:
            better += count
        prev_total, prev_old, prev_tag = total, old, tag
    return better, worse


class Queue:
    def __init__(self, raw, threshold, tagged):
        self.raw = raw
        self.values = tuple(v for (v,) in struct.iter_unpack("<f", raw))
        self.n = len(self.values)
        self.ordered = sorted(self.values)
        self.tagged = tagged
        self.threshold = threshold
        self.alerts = self.n - bisect_left(self.ordered, threshold)

    def measure(self, changes, affected):
        data = bytearray(self.raw)
        patch = {}
        for i, value in changes:
            check(
                i in affected and i not in patch and 0 <= value <= 1 and self.values[i] != value,
                "score patch",
            )
            struct.pack_into("<f", data, i * 4, value)
            check(struct.unpack_from("<f", data, i * 4)[0] == value, "float32 value")
            patch[i] = value
        old = sorted(self.values[i] for i in patch)
        new = sorted(patch.values())

        def bound(value, search=bisect_left):
            return self.n - search(self.ordered, value) + search(old, value) - search(new, value)

        fixed_tags = sorted(self.values[i] for i in self.tagged if i not in patch)
        better, worse = rank_changes(self.ordered, old, new, fixed_tags)
        movements = Counter(
            other_better=better,
            other_worse=worse,
            other_higher=0,
            other_lower=0,
            other_gained=0,
            other_lost=0,
        )
        flags = self.alerts
        for i in set(patch).union(self.tagged):
            was = self.values[i]
            now = patch.get(i, was)
            rank = self.n - bisect_left(self.ordered, was)
            updated = bound(now)
            gain = was < self.threshold <= now
            loss = now < self.threshold <= was
            flags += int(gain) - int(loss)
            group = "tag" if i in self.tagged else "other"
            for name, outcome in (
                ("higher", now > was),
                ("lower", now < was),
                ("better", updated < rank),
                ("worse", updated > rank),
                ("gained", gain),
                ("lost", loss),
            ):
                movements[group + "_" + name] += outcome
        tags = [patch.get(i, self.values[i]) for i in sorted(self.tagged)]
        bounds = [(bound(x, bisect_right) + 1, bound(x), int(x >= self.threshold)) for x in tags]
        ap = mean(sum(z >= x for z in tags) / bound(x) for x in tags)
        hits = sum(hit for _, _, hit in bounds)
        row = dict(
            ap=ap,
            median_tag_last=float(median(last for _, last, _ in bounds)),
            alerts=flags,
            hits=hits,
            unmatched=flags - hits,
            scores_sha256=sha(data),
            **movements,
        )
        return row, bounds


def summaries(folder, plan, rows):
    released = json.loads((folder / "summary.json").read_bytes())
    expected = [
        (arm, s)
        for arm in [*plan["fixed_arms"], *plan["placebos"]]
        for s in [*plan["seeds"], "mean"]
    ]
    check([(x["arm"], x["seed"]) for x in released] == expected, "summary order")
    for result in released:
        arm, seed = result["arm"], result["seed"]
        by_seed = [row for row in rows if seed == "mean" or row["seed"] == seed]
        group = [row for row in by_seed if row["arm"] == arm]
        scores = [row["ap"] for row in group]
        baseline = mean(row["ap"] for row in by_seed if row["arm"] == "full")
        values = dict(
            arm=arm,
            seed=seed,
            runs=len(group),
            ap=mean(scores),
            ap_min=min(scores),
            ap_max=max(scores),
            delta_full=mean(scores) - baseline,
        )
        for k in (
            "hits",
            "unmatched",
            "alerts",
            "tag_gained",
            "tag_lost",
            "other_gained",
            "other_lost",
        ):
            values[k] = mean(row[k] for row in group)
        compare(result, values, "summary")


def verify(folder=HERE / "results", inputs=False):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    design = (HERE / "design.json").read_bytes()
    check(sha(design) == LOCK == receipt["design"], "protocol")
    check(set(receipt["outputs"]) == FILES and receipt["thresholds"] == RULES, "receipt")
    plan = json.loads(design)
    for path, expected in receipt["outputs"].items():
        check(sha((folder / path).read_bytes()) == expected, path)
    if inputs:
        root = HERE.parents[1]
        for name, expected in receipt["inputs"].items():
            path = (root / name).resolve()
            check(path.is_relative_to(root) and sha(path.read_bytes()) == expected, name)
    proof = json.loads(gzip.decompress((folder / "ledger.json.gz").read_bytes()))
    all_tags, schemes = selection(folder, plan, proof)
    queries = earlier(proof, all_tags, schemes)
    test_tags = {i - FIRST for i in all_tags if i >= FIRST}
    contexts = table(folder, "history.csv", "arm draw population")
    age_rows = table(folder, "ages.csv", "arm endpoint")
    runs = table(folder, "runs.csv", "arm draw seed")
    details = table(folder, "tags.csv.gz", "arm draw seed tag")
    affected = {}
    for (arm, draw), mask in schemes.items():
        totals, affected[arm, draw], ages = memory(proof, queries, all_tags, mask)
        for name, counts in totals.items():
            compare(
                contexts.pop((arm, str(draw), name)),
                dict(arm=arm, draw=draw, population=name, **counts),
                "context",
            )
        if not draw:
            for side, values in zip(("source", "destination"), ages, strict=True):
                expected = dict(
                    arm=arm,
                    endpoint=side,
                    messages=len(values),
                    min_seconds=min(values) if values else "",
                    median_seconds=float(median(values)) if values else "",
                    max_seconds=max(values) if values else "",
                )
                compare(age_rows.pop((arm, side)), expected, "ages")
    rows = []
    for seed in plan["seeds"]:
        raw = base64.b64decode(proof["baseline"][str(seed)], validate=True)
        check(sha(raw) == ARCHIVED[seed], "archived scores")
        queue = Queue(raw, RULES[str(seed)], test_tags)
        for arm, draw in schemes:
            name = (arm, str(draw), str(seed))
            changes = proof["patches"].pop("/".join(name))
            values, bounds = queue.measure(changes, affected[arm, draw])
            row = dict(arm=arm, draw=draw, seed=seed, **values)
            compare(runs.pop(name), row, "paired score and rank")
            rows.append(row)
            for tag, (first, last, flag) in enumerate(bounds, 1):
                expected = dict(
                    arm=arm, draw=draw, seed=seed, tag=tag, first=first, last=last, flag=flag
                )
                compare(details.pop((*name, str(tag))), expected, "tag ranks")
    check(
        not contexts and not age_rows and not runs and not details and not proof["patches"],
        "extra rows",
    )
    summaries(folder, plan, rows)
    return len(schemes), len(rows), len(queries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    parser.add_argument("--inputs", action="store_true")
    args = parser.parse_args()
    masks, runs, queries = verify(args.folder, args.inputs)
    print(f"Verified {masks} schedules, {runs} paired rankings and {queries:,} affected queries.")
