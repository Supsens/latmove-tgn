"""Reconstruct and check the stream study with Python's standard library only."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from math import fsum
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
FILES = ("inputs.json", "context.csv", "queues.csv", "counts.csv", "summary.json")
CUTOFF = {42: 0.7447295784950256, 43: 0.5411739945411682, 44: 0.6024258136749268}
ARMS = ("sampled", "history", "full")
# Last included second, sampled rows, all rows, tags, sampled and full source-control reviews.
PREFIX = {
    1843200: (1852419, 4041, 1042207, 4, 4, 34),
    1929600: (1931895, 882, 243806, 1, 1, 39),
    2275200: (2303870, 12761, 3360749, 15, 18, 258),
    2304000: (2307167, 1368, 352492, 11, 11, 52),
    2361600: (2383984, 9661, 2611699, 9, 10, 163),
    2448000: (2468190, 8706, 2316705, 2, 3, 158),
    2534400: (2557047, 9879, 2622612, 8, 8, 188),
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_csv(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def read_queues(folder):
    queues, bounds = {}, {}
    for row in read_csv(folder / "queues.csv"):
        seed, arm, start = int(row["seed"]), row["arm"], int(row["start"])
        key = seed, arm, start
        check(seed in CUTOFF and arm in ARMS and start in PREFIX and key not in queues, "Queue key")
        _, n, m, tags, low, high = PREFIX[start]
        rows = m if arm == "full" else n
        first, last = int(row["first_full_id"]), int(row["last_full_id"])
        check(
            last - first + 1 == m and bounds.setdefault(start, (first, last)) == (first, last),
            "Inconsistent event bounds",
        )
        check(int(row["source_control"]) == (high if arm == "full" else low), "Source control")
        check(int(row["rows"]) == rows and int(row["tags"]) == tags, "Inventory")
        check(float(row["threshold"]) == CUTOFF[seed], "Frozen threshold")
        check(re.fullmatch("[a-f0-9]{64}", row["scores_sha256"]), "Score digest")
        alerts, hits = int(row["alerts"]), int(row["hits"])
        check(0 <= hits <= tags and 0 <= alerts - hits <= rows - tags, "Alert counts")
        queues[key] = dict(rows=rows, tags=tags, hits=hits, alerts=alerts)
    check(len(queues) == len(CUTOFF) * len(ARMS) * len(PREFIX), "Incomplete queues")
    last_id = -1
    for start in PREFIX:
        check(last_id < bounds[start][0], "Overlapping prefixes")
        last_id = bounds[start][1]
    return queues, bounds


def read_context(folder, bounds):
    tags, history = {}, {}
    for row in read_csv(folder / "context.csv"):
        uid, start, second = row["id"], int(row["start"]), int(row["second"])
        timeline = row["timeline"]
        check(
            timeline in ("sampled", "full") and (uid, timeline) not in history, "Duplicate context"
        )
        check(
            start in PREFIX
            and start <= second <= PREFIX[start][0]
            and bounds[start][0] <= int(uid) <= bounds[start][1],
            "Tag bounds",
        )
        check(tags.setdefault(uid, (start, second)) == (start, second), "Tag identity")
        history[uid, timeline] = {k: json.loads(row[k]) for k in ("source", "destination")}
    check(len(tags) == 50 and len(history) == 100, "Incomplete tag context")
    for a, iv in PREFIX.items():
        times = [t for s, t in tags.values() if s == a]
        check(len(times) == iv[3] and max(times) == iv[0], "Tag coverage")
    for (uid, _), sides in history.items():
        start, second = tags[uid]
        for messages in sides.values():
            check(len(messages) <= 4 and len({e[0] for e in messages}) == len(messages), "Slots")
            last_age = second - start
            for event, age, role in messages:
                check(
                    bounds[start][0] <= int(event) < int(uid)
                    and 0 < age <= last_age
                    and role in (-1, 0, 1),
                    "Invalid prior message",
                )
                if event in tags:
                    check(tags[event] == (start, second - age), "Prior tag time")
                last_age = age
    return tags, history


def read_counts(folder, queues, tags):
    counts = {k: {} for k in queues}
    scores = {(s, arm): {} for s in CUTOFF for arm in ARMS}
    for row in read_csv(folder / "counts.csv"):
        seed, arm, start = int(row["seed"]), row["arm"], int(row["start"])
        key, uid = (seed, arm, start), row["id"]
        check(key in counts and uid in tags and uid not in counts[key], "Count key")
        z, above, equal = float(row["score"]), int(row["above"]), int(row["equal"])
        check(0 <= z <= 1 and scores[seed, arm].setdefault(uid, z) == z, "Score drift")
        check(above >= 0 and equal >= 0 and above + equal <= queues[key]["rows"], "Rank bounds")
        counts[key][uid] = (above, equal)
    for key, q in queues.items():
        seed, arm, start = key
        check(counts[key].keys() == tags.keys(), "Missing rank")
        values = scores[seed, arm]
        local = Counter(z for uid, z in values.items() if tags[uid][0] == start)
        check(sum(n for z, n in local.items() if z >= CUTOFF[seed]) == q["hits"], "Hit mismatch")
        levels = {}
        for uid, pair in counts[key].items():
            z = values[uid]
            check(levels.setdefault(z, pair) == pair, "Different counts for score tie")
            if arm == "full":
                check(z == scores[seed, "history"][uid], "Gather changed score")
                check(
                    all(
                        x >= y
                        for x, y in zip(pair, counts[seed, "history", start][uid], strict=True)
                    ),
                    "Inconsistent subset",
                )
        prev = 0
        for z, (above, equal) in sorted(levels.items(), reverse=True):
            check(above >= prev and equal >= local[z], "Impossible ordering")
            prev = above + equal
            if z >= CUTOFF[seed]:
                check(prev <= q["alerts"], "Too few alerts")
            else:
                check(above >= q["alerts"], "Too many alerts")
    return scores, counts


def metrics(seed, arm, starts, tags, queues, scores, counts):
    values = {k: v for k, v in scores[seed, arm].items() if tags[k][0] in starts}
    rows = [queues[seed, arm, a] for a in starts]
    out = dict(seed=seed, arm=arm, threshold=CUTOFF[seed])
    out.update({k: sum(q[k] for q in rows) for k in ("rows", "tags", "alerts", "hits")})
    out["unmatched"] = out["alerts"] - out["hits"]
    ranks = {}
    for uid in values:
        pairs = [counts[seed, arm, a][uid] for a in starts]
        ranks[uid] = 1 + sum(x for x, _ in pairs), sum(x + y for x, y in pairs)
    # Each tie contributes its end-of-group precision once per positive in it.
    levels = Counter(values.values())
    ends = {z: ranks[uid][1] for uid, z in values.items()}
    hits, contributions = 0, []
    for level in sorted(levels, reverse=True):
        hits += levels[level]
        contributions.append(levels[level] * hits / ends[level])
    check(hits == out["tags"], "Positive counts")
    out["ap"] = fsum(contributions) / hits
    out["median_rank"] = median(r[1] for r in ranks.values())
    return out, ranks


def memory(history, ids, timeline, side):
    groups = [history[uid, timeline][side] for uid in ids]
    ages = [e[1] for g in groups for e in g]
    return dict(
        tags=len(ids),
        slots=len(ages),
        empty=sum(not g for g in groups),
        median_occupied=median(map(len, groups)) if groups else None,
        median_age=median(ages) if ages else None,
        with_prior_tag=sum(any((e[0], timeline) in history for e in g) for g in groups),
    )


def summarize(folder):
    queues, bounds = read_queues(folder)
    tags, history = read_context(folder, bounds)
    scores, counts = read_counts(folder, queues, tags)
    result = dict(
        seeds=list(CUTOFF),
        arms=list(ARMS),
        pooled=[],
        shifts=[],
        tags=[],
        flips=[],
        deletions=[],
        context=[],
        control=[],
    )
    omissions = [[a] for a in PREFIX] + [[a for a in PREFIX if a // 86400 == 26]]
    for timeline in ("sampled", "full"):
        controls = sum(r[5 if timeline == "full" else 4] for r in PREFIX.values())
        result["control"].append(dict(arm=timeline, alerts=controls, hits=50, ap=50 / controls))
        for side in ("source", "destination"):
            result["context"].append(
                dict(timeline=timeline, side=side, **memory(history, tags, timeline, side))
            )
    for seed, cutoff in CUTOFF.items():
        for arm in ARMS:
            args = tags, queues, scores, counts
            pooled, ranks = metrics(seed, arm, list(PREFIX), *args)
            result["pooled"].append(pooled)
            for omit in omissions:
                row, _ = metrics(seed, arm, [a for a in PREFIX if a not in omit], *args)
                result["deletions"].append(dict(omit=omit, **row))
            for a in PREFIX:
                row, local = metrics(seed, arm, [a], *args)
                result["shifts"].append(dict(start=a, end=PREFIX[a][0], **row))
                for uid in sorted(local, key=int):
                    z = scores[seed, arm][uid]
                    result["tags"].append(
                        dict(
                            id=uid,
                            start=a,
                            second=tags[uid][1],
                            seed=seed,
                            arm=arm,
                            score=z,
                            first_rank=ranks[uid][0],
                            last_rank=ranks[uid][1],
                            shift_rank=local[uid][1],
                            hit=z >= cutoff,
                        )
                    )
        before, after = [
            {uid for uid, z in scores[seed, arm].items() if z >= cutoff}
            for arm in ("sampled", "history")
        ]
        result["flips"].append(
            dict(
                seed=seed,
                lost=len(before - after),
                gained=len(after - before),
                kept=len(before & after),
                missed=len(tags.keys() - before - after),
            )
        )
    return result


def publish(folder):
    summary = summarize(folder)
    folder.joinpath("summary.json").write_bytes(
        (json.dumps(summary, separators=(",", ":"), allow_nan=False) + "\n").encode()
    )
    manifest = {name: digest(folder / name) for name in FILES}
    (folder / "receipt.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())


def verify(folder=HERE, *, inputs=False):
    manifest = json.loads((folder / "receipt.json").read_bytes())
    check(manifest == {name: digest(folder / name) for name in FILES}, "Changed evidence")
    if inputs:
        meta = json.loads((folder / "inputs.json").read_bytes())
        for path, expected in meta["inputs"].items():
            check(digest(HERE.parents[1] / path) == expected, f"Changed input {path}")
    summary = summarize(folder)
    check(summary == json.loads((folder / "summary.json").read_bytes()), "Summary mismatch")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--inputs", action="store_true", help="Also hash local source inputs")
    args = parser.parse_args()
    data = verify(args.folder, inputs=args.inputs)
    print("Verified 7 prefixes, 50 linked tags, 63 queues and 9 pooled comparisons.")
