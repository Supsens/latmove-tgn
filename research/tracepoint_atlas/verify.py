"""Standalone standard-library check of the compact Atlas release."""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path
from statistics import median


def check(ok, message):
    if not ok:
        raise ValueError(message)


def stable(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def receipts(events):
    tx = defaultdict(list)
    last = -1
    for i, e in enumerate(events):
        t = int(e["time"])
        check(last < t and int(e["started"]) <= t <= int(e["completed"]), "Incorrect timestamp")
        check((e["outcome"] == "success") == (e["status"] == 200), "Outcome mismatch")
        last = t
        tx[e["tx"]].append(i)
    truth = set()
    for ids in tx.values():
        if len(ids) == 1:
            check(events[ids[0]]["operation"] == "single", "Incomplete transaction")
            continue
        check(len(ids) == 2, "Unexpected workflow size")
        a, b = (events[i] for i in ids)
        check(
            a["step"] == 0
            and b["step"] == 1
            and a["to"] == b["from"]
            and a["operation"] == b["operation"] == "business"
            and a["status"] == b["status"] == 200
            and int(a["time"]) <= int(b["started"]) <= int(b["completed"]) <= int(a["completed"]),
            "Receipt pairing error",
        )
        truth.add(tuple(ids))
    check(len(truth) == 32 and len(tx) == 96, "Transaction coverage mismatch")
    return truth


def propose(events, model, timing):
    """An independent implementation specialized to the strictly ordered lab records."""
    site = "observed-auth"
    keys = [stable((site, stable((site, e["id"])))) for e in events]
    good = [i for i, e in enumerate(events) if e["outcome"] == "success"]
    times = [int(e["time"]) for e in events]
    for n, j in enumerate(good):
        b = events[j]
        relay = b["from"]
        earlier = good[:n]
        prior = [i for i in earlier if events[i]["principal"] == b["principal"]]
        share = sum(events[i]["from"] == relay for i in prior) / len(prior) if prior else 0.0
        ticks = [times[i] for i in earlier if relay in (events[i]["from"], events[i]["to"])][-9:]
        scale = median(y - x for x, y in pairwise(ticks)) if len(ticks) > 1 else 0
        kept = 0
        for pos in reversed(range(n)):
            i = earlier[pos]
            a = events[i]
            gap = times[j] - times[i]
            if a["to"] != relay or a["from"] == b["to"] or gap > 86400 * 10**9:
                continue
            same = int(a["principal"] == b["principal"])
            between = earlier[pos + 1 :]
            features = (
                same,
                math.log1p(gap / 1e9),
                sum(events[x]["to"] == relay for x in between),
                sum(events[x]["from"] == relay for x in between),
                gap / scale if scale else 0.0,
                share,
            )
            z = model["intercept"] + sum(
                (f - mu) / sd * w
                for f, mu, sd, w in zip(
                    features, model["mean"], model["scale"], model["coefficients"], strict=True
                )
            )
            scores = dict(
                local=1 / (1 + math.exp(-z)),
                gap=gap,
                timing=timing[same, (len(between) + 1).bit_length() - 1],
            )
            yield (i, j), (a["from"], relay, b["to"]), stable((keys[i], keys[j])), scores
            kept += 1
            if kept == 32:
                break


def verify_block(block, model, timing, atlas):
    events = block["events"]
    truth = receipts(events)
    pairs = {(p["a"], p["b"]): p for p in block["pairs"]}
    check(len(pairs) == len(block["pairs"]) and truth <= pairs.keys(), "Missing evidence")
    proposals = list(propose(events, model, timing))
    check(len(proposals) == block["candidates"], "Proposal count differs")
    routes = {key: path for key, path, _, _ in proposals}
    check(pairs.keys() <= routes.keys(), "Impossible pair")
    for key, _, cid, scores in proposals:
        if key in pairs:
            p = pairs[key]
            check(p["truth"] == (key in truth) and p["id"] == cid, "Incorrect match or pair ID")
            check(p["gapNs"] == scores["gap"], "Incorrect elapsed time")
            for name, value in scores.items():
                check(abs(value - p["scores"][name]) <= 1e-12, f"Score differs for {name}")
    for method in atlas["arms"]:
        arm = method["id"]
        if arm in ("local", "timing", "gap"):
            direction = 1 if arm == "gap" else -1
            ordered = sorted(proposals, key=lambda r: (direction * r[3][arm], r[2]))
        else:
            ordered = None
        for pos, cap in enumerate(atlas["caps"]):
            ranks = {key: p["ranks"][arm][pos] for key, p in pairs.items()}
            if ordered is not None:
                seen, expected = set(), {}
                for key, path, _, _ in ordered:
                    if cap == 0 or path not in seen:
                        expected[key] = len(expected) + 1
                        seen.add(path)
                check(all(expected.get(key) == r for key, r in ranks.items()), "Rank differs")
            represented = sum(ranks[key] is not None for key in truth)
            for k in atlas["budgets"]:
                top = {key for key, r in ranks.items() if r is not None and r <= k}
                check(
                    {ranks[t] for t in top} == set(range(1, k + 1)) and len(top) == k,
                    "Queue missing a rank",
                )
                paths = len({routes[t] for t in top})
                check(not cap or paths == k, "Repeated route")
                yield (
                    (arm, cap, k),
                    dict(
                        hits=len(top & truth),
                        reviews=k,
                        routes=paths,
                        refs=len(truth),
                        represented=represented,
                    ),
                )


def verify(directory):
    def read(name):
        return json.loads((directory / name).read_bytes())

    def table(name):
        with (directory / name).open(encoding="utf8", newline="") as f:
            return list(csv.DictReader(f))

    for name, digest in read("summary.json")["sha256"].items():
        check(Path(name).name == name, "Unexpected file path")
        check(
            hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest,
            f"SHA-256 mismatch in {name}",
        )
    atlas = read("atlas.json")
    model = read("local-model.json")
    timing = {(int(r["equal"]), int(r["bin"])): float(r["score"]) for r in table("timing.csv")}
    expected = {
        (r["capture"], int(r["block"]), r["arm"], int(r["cap"]), int(r["k"])): r
        for r in table("blocks.csv")
    }
    check(len(expected) == 6000, "Missing block rows")
    seen, proposals = set(), 0
    for capture in atlas["captures"]:
        totals = defaultdict(Counter)
        for block in capture["blocks"]:
            seen.update(e["id"] for e in block["events"])
            proposals += block["candidates"]
            for key, result in verify_block(block, model, timing, atlas):
                row = expected.pop((capture["id"], block["id"], *key))
                check(all(int(row[k]) == v for k, v in result.items()), "Block metrics differ")
                totals[key].update(result)
        for curve in capture["curves"]:
            total = totals.pop((curve["arm"], curve["cap"], curve["k"]))
            check(all(curve[k] == v for k, v in total.items()), "Curve differs")
        check(not totals, "Missing curve")
    check(not expected and len(seen) == 7680 and proposals == 55913, "Release inventory differs")
    print("Verified hashes, 7,680 observations, 1,920 receipt pairs and 6,000 block results.")
    print("Rebuilt 55,913 proposals and local, timing and shortest-gap rankings from passive data.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", nargs="?", type=Path, default=Path(__file__).resolve().parent / "results"
    )
    verify(parser.parse_args().directory)
