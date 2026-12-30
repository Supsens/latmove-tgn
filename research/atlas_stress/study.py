"""Frozen AuthChain scores, controlled perturbations of downstream aliases only."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAMILIES = HERE.parent / "atlas_families"
sys.path.insert(0, str(FAMILIES))
import context  # noqa: E402

INPUT = FAMILIES / "results"
DRAWS = 32
K = 5
METRICS = [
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


def perturb(version, aliases, family, references, background, positives):
    yield "original", 0, aliases
    for draw in range(1, DRAWS + 1):

        def digest(key, draw=draw):
            return hashlib.sha256(f"atlas|{version}|{draw}|{key}".encode()).digest()

        pool = sorted(background, key=digest)
        before = dict(zip(positives, pool[: len(positives)], strict=True))
        after = dict(zip(positives, pool[len(positives) : 2 * len(positives)], strict=True))
        assigned = {i: before.get(a, a) for i, a in aliases.items()}
        paths = sorted(references, key=lambda name: digest(f"{family}|{name}"))
        for name, count in [("shared", 0), ("half", 15), ("all", 30)]:
            for label in paths[:count]:
                for i in references[label][1:]:
                    assigned[i] = after[aliases[i]]
            yield name, draw, assigned.copy()


def counts(paths, queue, refs, rank):
    n = len(queue)
    if n < K:
        raise ValueError("Insufficient candidates")
    total = len(refs & queue)
    selected = set()
    if rank is None:
        reads = K * sum(map(len, queue)) / n
        exact = K * total / n
        overlap = Counter()
        by_pair = {p: ref for ref in refs for p in pairwise(ref)}
        for path in queue:
            overlap.update({by_pair[p] for p in pairwise(path) if p in by_pair})
        adjacent = sum(1 - math.comb(n - hits, K) / math.comb(n, K) for hits in overlap.values())
    else:
        reviewed = sorted(queue, key=rank.__getitem__)[:K]
        selected = refs.intersection(reviewed)
        pairs = {p for path in reviewed for p in pairwise(path)}
        reads = sum(map(len, reviewed))
        exact = len(selected)
        adjacent = sum(any(p in pairs for p in pairwise(ref)) for ref in refs)
    return [len(refs), len(paths), len(refs & paths), n, total, K, reads, adjacent, exact], selected


def audit(data, aliases, pairs):
    version = data["id"]
    source = data["events"]
    positives = sorted({aliases[i] for i, e in source.items() if e["truth"]})
    background = set(aliases.values()) - set(positives)
    for family, ids in data["split"].items():
        labeled = defaultdict(list)
        for i in ids:
            if source[i]["truth"]:
                labeled[source[i]["pathId"]].append(i)
        refs = {tuple(p) for p in labeled.values()}
        events = {i: {k: source[i][k] for k in ("from", "to", "time", "id")} for i in ids}
        host, maximal = context.candidates(events, False)
        # Rankings are fixed for all interventions. A subinventory inherits the same order.
        ranks = {("uniform", "-"): None}
        for cell in data["cells"]:
            if cell["family"] != family or cell["method"] != "tgn":
                continue
            for i, s in zip(ids, cell["scores"], strict=True):
                events[i]["score"] = s
            for policy in ("shortest", "peak", "geometric"):
                key = (policy, "-" if policy == "shortest" else cell["seed"])
                if key not in ranks:
                    ordered = context.order(host, events, policy)
                    ranks[key] = {p: pos for pos, p in enumerate(ordered)}

        for condition, draw, users in perturb(
            version, aliases, family, labeled, background, positives
        ):
            changes = {p: sum(users[i] != users[j] for i, j in pairwise(p)) for p in host}
            strict = {}
            for rule, limit in (("host", 4), ("equal", 0), ("one", 1)):
                if rule == "host" and draw:
                    continue
                paths = {p for p in host if changes[p] <= limit}
                subpaths = {a for p in paths if len(p) > 2 for a in (p[1:], p[:-1])}
                queue = paths - subpaths
                if rule == "host" and queue != maximal:
                    raise ValueError("Host inventory mismatch")
                for (policy, seed), rank in ranks.items():
                    stats, selected = counts(paths, queue, refs, rank)
                    if condition == "half" and rank is not None:
                        if rule == "equal":
                            strict[policy, seed] = selected
                        else:
                            prior = strict[policy, seed]
                            added = selected - prior
                            switched = sum(changes[p] for p in added)
                            pairs[version, policy].append(
                                [
                                    len(prior),
                                    len(prior & selected),
                                    len(prior - selected),
                                    len(added) - switched,
                                    switched,
                                    len(selected),
                                ]
                            )
                    yield [
                        version,
                        condition,
                        rule,
                        policy,
                        family,
                        seed,
                        draw,
                        *stats,
                    ]


def aggregate(rows, by_family):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[: 6 if by_family else 4])].append(row)
    for key, group in groups.items():
        draw_hits = defaultdict(list)
        for row in group:
            draw_hits[row[6]].append(row[-1])
        scale = 1 if by_family else 4
        hits = [scale * statistics.fmean(v) for v in draw_hits.values()]
        means = [scale * statistics.fmean(r[i] for r in group) for i in range(7, 7 + len(METRICS))]
        yield [*key, len(hits), *means, min(hits), max(hits)]


def table(header, rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for r in rows:
        writer.writerow([round(v, 9) if isinstance(v, float) else v for v in r])
    return buf.getvalue().encode()


def generate(out):
    rows = []
    pairs = defaultdict(list)
    aliases = json.loads((INPUT / "principals.json").read_bytes())
    for version in ("v1", "v2"):
        data = json.loads(gzip.decompress((INPUT / f"{version}.json.gz").read_bytes()))
        rows.extend(audit(data, aliases[version], pairs))
    out.mkdir(parents=True, exist_ok=True)
    key = ["fixture", "condition", "rule", "policy", "family", "seed"]
    raw = table([*key, "draw", *METRICS], rows)
    (out / "draws.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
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
    changes = [
        [v, policy, *(4 * statistics.fmean(c) for c in zip(*values, strict=True))]
        for (v, policy), values in pairs.items()
    ]
    (out / "paired.csv").write_bytes(table(header, changes))
    for name, detailed in (("summary", False), ("families", True)):
        head = [*(key if detailed else key[:4]), "draws", *METRICS, "exactMin", "exactMax"]
        (out / f"{name}.csv").write_bytes(table(head, aggregate(rows, detailed)))
    print(f"Wrote {len(rows)} paired observations to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    generate(parser.parse_args().out)
