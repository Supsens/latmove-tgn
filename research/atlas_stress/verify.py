"""Independently recompute every ranking, ledger entry and aggregate. Standard library only."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
from statistics import fmean

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "atlas_families/results"
SHA256 = {
    "v1.json.gz": "7473646e1dbb14499805dcbc83b5d238088e162ec4e04b467934e79a646a069b",
    "v2.json.gz": "1bfbbebcfa842bfa74c2df34c2dbe0a68b990e49edc8010d58c01bee8fa0d2a9",
    "principals.json": "d223dabc3c1b30ba5b98e604171e8ae7c20632cd45e2c67de0f130b07f698ab6",
}
KEY = ["fixture", "condition", "rule", "policy", "family", "seed", "draw"]
FIELDS = [
    "references",
    "proposals",
    "generated",
    "candidates",
    "retained",
    "reviews",
    "edgeReads",
    "adjacent",
    "exact",
]


def require(condition, error):
    if not condition:
        raise ValueError(error)


def read(name):
    raw = (SOURCE / name).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SHA256[name], f"Changed input {name}")
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def host_paths(events):
    # Process edges chronologically, extending only previously completed prefixes.
    ends = defaultdict(list)
    for i, e in events.items():
        start, end = e["from"], e["to"]
        require(start != end, "Self-loop")
        ends[end].append((i,))
        for p in ends[start]:
            if (
                len(p) < 5
                and 0 < e["time"] - events[p[-1]]["time"] <= 1800
                and all(events[j]["from"] != end for j in p)
            ):
                ends[end].append((*p, i))
    return {p for group in ends.values() for p in group if len(p) >= 2}


def priorities(events, scores, host):
    ranks = defaultdict(dict)
    for p in host:
        digest = hashlib.sha256("|".join(events[i]["id"] for i in p).encode()).digest()
        gap = sum(events[b]["time"] - events[a]["time"] for a, b in pairwise(p)) / (len(p) - 1)
        ranks["shortest", "-"][p] = gap, digest
        for seed, lookup in scores.items():
            vals = [lookup[i] for i in p]
            ranks["peak", seed][p] = -max(vals), digest
            geom = math.prod(max(x, 1e-12) for x in vals) ** (1 / len(vals))
            ranks["geometric", seed][p] = -geom, digest
    return {k: sorted(host, key=v.__getitem__) for k, v in ranks.items()}


def evaluate(host, refs, changes, ranks, limit):
    allowed = {p for p in host if changes[p] <= limit}
    queue = allowed.copy()
    for p in allowed:
        for size in range(2, len(p)):
            for j in range(len(p) - size + 1):
                queue.discard(p[j : j + size])
    n, hits = len(queue), len(refs & queue)
    require(n >= 5, "Short queue")
    prefix = [30, len(allowed), len(refs & allowed), n, hits, 5]
    paired = defaultdict(set)
    for p in queue:
        for ab in pairwise(p):
            paired[ab].add(p)
    matches = [set().union(*(paired[ab] for ab in pairwise(ref))) for ref in refs]
    any_pair = sum(1 - math.prod(1 - len(m) / (n - i) for i in range(5)) for m in matches)
    yield "uniform", "-", [*prefix, 5 * fmean(map(len, queue)), any_pair, 5 * hits / n], None
    for (policy, seed), ordered in ranks.items():
        top = set([p for p in ordered if p in queue][:5])
        adjacent = sum(not m.isdisjoint(top) for m in matches)
        yield policy, seed, [*prefix, sum(map(len, top)), adjacent, len(top & refs)], top


def replay(v, users, paired):
    data = read(v + ".json.gz")
    source = data["events"]
    positive = sorted({users[i] for i, e in source.items() if e["truth"]})
    background = {users[i] for i, e in source.items() if not e["truth"]}
    require(len(positive) == 12 and len(background) == 80 and background.isdisjoint(positive), v)
    for family, ids in data["split"].items():
        events = {i: source[i] for i in ids}
        scores = {
            str(c["seed"]): dict(zip(ids, c["scores"], strict=True))
            for c in data["cells"]
            if c["method"] == "tgn" and c["family"] == family
        }
        require(set(scores) == {"42", "43", "44"}, family)
        paths = defaultdict(list)
        for i, e in events.items():
            if e["truth"]:
                paths[e["pathId"]].append(i)
        host = host_paths(events)
        refs = {tuple(p) for p in paths.values()}
        require(
            len(refs) == 30 and refs <= host and all(len({users[i] for i in p}) == 1 for p in refs),
            family,
        )
        ranks = priorities(events, scores, host)
        for draw in range(33):
            salt = f"atlas|{v}|{draw}|"
            pool = sorted((hashlib.sha256((salt + a).encode()).hexdigest(), a) for a in background)
            order = sorted(
                (hashlib.sha256(f"{salt}{family}|{name}".encode()).hexdigest(), name)
                for name in paths
            )
            arms = [("shared", 0), ("half", 15), ("all", 30)] if draw else [("original", 0)]
            for condition, count in arms:
                mask = {name for _, name in order[:count]}
                labels = {i: users[i] for i in ids}
                if draw:
                    for i, e in events.items():
                        if e["truth"]:
                            offset = 12 if e["pathId"] in mask and e["step"] > 1 else 0
                            labels[i] = pool[offset + positive.index(users[i])][1]
                changes = {p: sum(labels[a] != labels[b] for a, b in pairwise(p)) for p in host}
                require(sum(changes[r] for r in refs) == count, (condition, count))
                rules = {"equal": 0, "one": 1}
                if not draw:
                    rules["host"] = 4
                old = {}
                for rule, limit in rules.items():
                    for policy, seed, stats, top in evaluate(host, refs, changes, ranks, limit):
                        if count == 15 and top is not None:
                            if rule == "equal":
                                old[policy, seed] = top
                            else:
                                for p in refs:
                                    a = p in old[policy, seed]
                                    b = p in top
                                    new = b and not a
                                    paired[v, policy].append(
                                        (
                                            a,
                                            a and b,
                                            a and not b,
                                            new and changes[p] == 0,
                                            new and changes[p] == 1,
                                            b,
                                        )
                                    )
                        yield (v, condition, rule, policy, family, seed, str(draw)), stats


def compare(path, header, expected):
    opener = gzip.open if path.suffix == ".gz" else open
    pending = dict(expected)
    with opener(path, "rt", encoding="utf8", newline="") as handle:
        reader = csv.reader(handle)
        require(next(reader) == header, path)
        key_size = len(next(iter(pending)))
        for row in reader:
            key = tuple(row[:key_size])
            values = pending.pop(key)
            for field, v, x in zip(header[key_size:], values, row[key_size:], strict=True):
                require(abs(v - float(x)) <= 5.01e-10, (key, field, v, x))
    require(not pending, f"{len(pending)} missing rows in {path.name}")


def verify(directory):
    aliases = read("principals.json")
    paired = defaultdict(list)
    rows = {k: r for v in ("v1", "v2") for k, r in replay(v, aliases[v], paired)}
    require(len(rows) == 12480, "Incomplete experiment")
    compare(directory / "draws.csv.gz", KEY + FIELDS, rows)
    header = [
        "fixture",
        "policy",
        "equalHits",
        "kept",
        "lost",
        "addedStable",
        "addedSwitched",
        "oneHits",
    ]
    paired_means = {
        k: [120 * fmean(x) for x in zip(*group, strict=True)] for k, group in paired.items()
    }
    compare(directory / "paired.csv", header, paired_means)
    for size, name in ((4, "summary"), (6, "families")):
        groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        for key, stats in rows.items():
            groups[key[:size]][key[-1]][key[4]].append(stats)
        expected = {}
        for key, draws in groups.items():
            totals = []
            for slices in draws.values():
                means = [
                    [fmean(col) for col in zip(*fits, strict=True)] for fits in slices.values()
                ]
                totals.append([sum(col) for col in zip(*means, strict=True)])
            exact = [t[-1] for t in totals]
            avg = [fmean(col) for col in zip(*totals, strict=True)]
            expected[key] = [len(draws), *avg, min(exact), max(exact)]
        header = [*KEY[:size], "draws", *FIELDS, "exactMin", "exactMax"]
        compare(directory / (name + ".csv"), header, expected)
    print("Verified 12,480 ledger rows, 576 family rows, 72 summary rows and 6 paired rows.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE / "results")
    verify(parser.parse_args().directory)
