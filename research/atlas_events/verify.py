"""Check the published rank ledgers independently using only the Python standard library."""

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def rank_summary(tags, model):
    """Place all retained labels first or last in each tie, reusing no rank twice."""
    column = "sourceRank" if model == "source" else model
    actual = {t["id"]: int(t[column]) for t in tags}
    groups = Counter((int(t[model + "_first"]), int(t[model + "_last"])) for t in tags)
    earliest, latest = [], []
    previous, count, total_precision = 0, 0, 0
    for (first, last), n in sorted(groups.items()):
        check(previous < first <= last and last - first + 1 >= n, "Impossible tie interval")
        earliest.extend(range(first, first + n))
        latest.extend(range(last - n + 1, last + 1))
        count += n
        total_precision += n * count / last
        previous = last
    check(len(set(actual.values())) == len(tags), "Repeated rank")
    for t in tags:
        check(
            int(t[model + "_first"]) <= actual[t["id"]] <= int(t[model + "_last"]),
            "Rank outside tie",
        )
    return actual, earliest, latest, total_precision / len(tags)


def recovered(summary, k):
    actual, earliest, latest, _ = summary
    ids = {event for event, rank in actual.items() if rank <= k}
    return ids, sum(r <= k for r in latest), sum(r <= k for r in earliest)


def check_sources(root, data):
    control = data["sourceControl"]
    hosts = read(root / "source_hosts.csv")
    src = {r["source"] for r in hosts if r["split"] == "train" and int(r["tagged"])}
    check(len(src) == control["trainSources"], "Training support")
    for row in read(root / "source_control.csv"):
        split = row["split"]
        rows = [r for r in hosts if r["split"] == split]
        check({r["source"] for r in rows} == src, "Different source list")
        reviews = sum(int(r["events"]) for r in rows)
        hits = sum(int(r["tagged"]) for r in rows)
        check(int(row["reviews"]) == reviews and int(row["hits"]) == hits, "Source totals")
        if split != "train":
            check(
                control[split + "Reviews"] == reviews and control[split + "Hits"] == hits,
                "Source count in JSON",
            )
    prefixes = read(root / "prefix_workload.csv")
    for metric, name in (
        ("sample_reviews", "sampledPrefixReviews"),
        ("sample_events", "sampledPrefixEvents"),
        ("full_reviews", "fullPrefixReviews"),
        ("full_events", "fullPrefixEvents"),
    ):
        check(sum(int(row[metric]) for row in prefixes) == control[name], "Prefix count")
    check(sum(int(row["linked_tags"]) for row in prefixes) == data["positives"], "Prefix tags")
    check(all(t["source"] in src for t in data["tags"]), "Missed tagged source")


def verify(root=HERE):
    receipt = json.loads((root / "receipt.json").read_bytes())
    for name, reference in receipt["outputs"].items():
        check(
            hashlib.sha256((root / name).read_bytes()).hexdigest() == reference, f"Changed {name}"
        )
    tags = read(root / "tagged_ranks.csv")
    data = json.loads((root / "budget.json").read_bytes())
    covered = [t for t in tags if t["covered"] == "True"]
    check(len(tags) == len({t["id"] for t in tags}) == data["positives"], "Tag count")
    check(len(covered) == data["covered"], "Structural coverage")
    for row, item in zip(tags, data["tags"], strict=True):
        check(
            all(row[key] == ("" if value is None else str(value)) for key, value in item.items()),
            "Tag details differ from JSON",
        )
    check_sources(root, data)
    models = {**data["models"], "source": data["sourceControl"]}
    all_ranks = {m: rank_summary(tags, m) for m in models}
    with_context = {m: rank_summary(covered, m) for m in models}
    for m, model in models.items():
        check(math.isclose(model["ap"], all_ranks[m][-1], rel_tol=1e-12), "AP mismatch")
        key = "test" if m == "source" else "frozen"
        ids, lo, hi = recovered(all_ranks[m], model[key + "Reviews"])
        check(lo == hi == len(ids) == model[key + "Hits"], "Frozen endpoint")
    common = read(root / "common_ranks.csv")
    table = {(int(t["k"]), t["model"]): t for t in read(root / "budget.csv")}
    overlaps = {(int(t["k"]), t["comparator"]): t for t in read(root / "overlap.csv")}
    check([p["k"] for p in data["points"]] == [*range(1, 501), 750, 1000], "Budgets")
    for p in data["points"]:
        k, sets = p["k"], {}
        for m in models:
            ids, low, high = recovered(all_ranks[m], k)
            sets[m] = ids
            available, cmin, cmax = recovered(with_context[m], k)
            expected = dict(
                hits=len(ids),
                min=low,
                max=high,
                covered=len(available),
                coveredMin=cmin,
                coveredMax=cmax,
            )
            check(
                expected == p[m] and all(int(table[k, m][a]) == b for a, b in expected.items()),
                f"Incorrect {m} result at k={k}",
            )
        for m in ("history", "broad"):
            graph, other = sets["graph"], sets[m]
            shared = sum(int(t["graph"]) <= k and int(t[m]) <= k for t in common)
            pair = dict(
                both=len(graph & other),
                graphOnly=len(graph - other),
                otherOnly=len(other - graph),
                neither=len(tags) - len(graph | other),
                sharedReviews=shared,
            )
            check(
                pair == p["graph_" + m]
                and all(int(overlaps[k, m][a]) == b for a, b in pair.items()),
                f"Incorrect overlap at k={k}",
            )
    return len(data["points"])


if __name__ == "__main__":
    print(f"Verified {verify()} budgets, AP, source totals, tie bounds and paired overlap.")
