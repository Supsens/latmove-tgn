"""Rebuild both paired rankings and verify the original sample from frozen scores."""

import argparse
import base64
import gzip
import hashlib
import json
import math
import struct
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import accumulate
from pathlib import Path

HOME = Path(__file__).resolve().parent
SOURCE = HOME.parent / "atlas_continuous" / "results"
DESIGN = "dfd1d45b9c03e33f4f0a6b775959965e5b9bbe3bc6cf887c68c4c7b16ed0b5d8"
SAMPLE = "b4e63151793d9f21f985788c39b0c320dfff82df5807d52468dbd0ab911c1a29"
TAGS = "73e1548d04a45ba12ff2000d47b38c5c5e170771fbd03311359f5b7684da730e"
THIN = {
    "thin-joint-42": "00fc435dbf57edbbd73057d9323027bcbe45859c181756538910b533c2f065c5",
    "thin-joint-43": "ce7548ed1ccfae029b3f9579a63a8ab3499b83cdd150241bd7695c6e82c5468d",
    "thin-joint-44": "f9088af3820f348c347d129b6f94660ba5f050c4c1048e4b2c9eaa6ef807acb9",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unpack(x, n):
    return struct.unpack(f"<{n}I", base64.b64decode(x, validate=True))


def restore(data, n):
    def values(words):
        v = struct.unpack(f"<{n}f", struct.pack(f"<{n}I", *words))
        require(all(0 <= r <= 1 for r in v), "Invalid probability")
        return v

    def step(x, delta):
        return tuple(u ^ v for u, v in zip(x, unpack(delta, n), strict=True))

    before = unpack(data["original"], n)
    forward = step(before, data["layout"])
    reverse = step(forward, data["order"])
    return values(before), values(forward), values(reverse)


def checked_ids(packed, n, expected):
    require(hashlib.sha256(struct.pack(f"<{n}I", *packed)).hexdigest() == expected, "Ordinals")


def population(rows, metadata, coverage):
    idx = list(accumulate(unpack(rows["ids"], 250050)))
    checked_ids(idx, 250050, SAMPLE)
    positives = [int(r["id"]) for r in metadata["tags"]]
    checked_ids(positives, 50, TAGS)
    anchors = [bisect_left(idx, j) for j in positives]
    require([idx[j] for j in anchors] == positives, "Tag positions")
    flags = base64.b64decode(rows["flags"], validate=True)
    require(len(flags) == len(idx), "Sample flags")
    log = rows["observations"]
    require([r["day"] for r in log] == list(range(21, 30)), "Test horizon")
    combined = [0] * 16
    start = 149156214
    for row in log:
        d = row["day"]
        actual = coverage[d]
        require(row["score_hash"] == actual["hashes"][f"scores{d:02d}.f32"], "Original scores")
        require(row["first"] == start and row["rows"] == actual["rows"], "Day size")
        lower = bisect_left(idx, start)
        start += row["rows"]
        upper = bisect_left(idx, start)
        require(row["sampled"] == actual["sampled"] == upper - lower, "Sample totals")
        hist = row["histogram"]
        require(sum(hist) == row["rows"] and len(hist) == 16, "Census exposure")
        sample = Counter(flags[lower:upper])
        for bitset, cnt in enumerate(hist):
            require(cnt >= sample[bitset], "Exposure population")
            combined[bitset] += cnt
    require(start == 215755807, "Census size")

    def totals(hist):
        # A multiset change requires different IDs and different ordered messages.
        require(
            all(not v or k in (0, 1, 3, 5, 7, 15) for k, v in enumerate(hist)), "Impossible state"
        )
        return dict(
            rows=sum(hist),
            orderedIDs=sum(hist[1:]),
            memberIDs=hist[3] + hist[7] + hist[15],
            orderedMessages=hist[5] + hist[7] + hist[15],
            permutations=hist[5] + hist[7],
            multiset=hist[15],
        )

    require(max(flags) < 16, "Invalid flags")
    counts = dict(census=totals(combined), sample=totals([flags.count(k) for k in range(16)]))
    counts["tags"] = totals([sum(flags[i] == k for i in anchors) for k in range(16)])
    return flags, anchors, counts


def crosscheck(original, anchors, model):
    tags = [original[j] for j in anchors]
    require(model["tag_scores"] == tags, "Different archived tag scores")
    lo = 0
    for day in model["cohorts"]["sample"]:
        hi = lo + day["rows"]
        ordered = sorted(original[lo:hi])

        def boundary(t, ordered=ordered):
            return len(ordered) - bisect_right(ordered, t), bisect_right(ordered, t) - bisect_left(
                ordered, t
            )

        for i, score in enumerate(tags):
            require(boundary(score) == (day["above"][i], day["equal"][i]), "Daily tag rank")
        require(
            day["cut"] == [list(boundary(r["threshold"])) for r in model["rules"]],
            "Daily decisions",
        )
        lo = hi
    require(lo == len(original), "Population")


def decisions(values, rule):
    t = rule["threshold"]
    return bytes(v >= t for v in values) if rule["inclusive"] else bytes(v > t for v in values)


def describe(values, anchors, rules):
    tags = [values[i] for i in anchors]
    ordered = sorted(values)
    ranks = [len(values) - bisect_left(ordered, t) for t in tags]
    precision = [sum(u >= s for u in tags) / r for s, r in zip(tags, ranks, strict=True)]
    outcome = {}
    for rule in rules:
        flags = decisions(values, rule)
        hits = sum(flags[i] for i in anchors)
        outcome[rule["name"]] = dict(alerts=sum(flags), hits=hits, unmatched=sum(flags) - hits)
    return dict(ap=math.fsum(precision) / len(tags), tagRanks=ranks, rules=outcome)


def differences(a, b, positions, flags, rules):
    delta = [abs(x - y) for x, y in zip(a, b, strict=True)]
    effect = dict(
        maximum=max(delta),
        changed=sum(x > 0 for x in delta),
        changedTags=sum(delta[i] > 0 for i in positions),
        maximumTag=max(delta[i] for i in positions),
        material=sum(x > 1e-6 for x in delta),
        materialTags=sum(delta[i] > 1e-6 for i in positions),
        materialSameMultiset=sum(d > 1e-6 and f != 15 for d, f in zip(delta, flags, strict=True)),
        sameMultisetMaximum=max(
            (d for d, f in zip(delta, flags, strict=True) if f != 15), default=0
        ),
        flips={},
    )
    for r in rules:
        x, y = decisions(a, r), decisions(b, r)
        changed = [i for i, (u, v) in enumerate(zip(x, y, strict=True)) if u != v]
        effect["flips"][r["name"]] = dict(
            rows=len(changed),
            tags=sum(x[i] != y[i] for i in positions),
            sameMultiset=sum(flags[i] != 15 for i in changed),
        )
    return effect


def summarize(data, main, info):
    flags, indices, counts = population(data, main, info["coverage"])
    weights = {
        **THIN,
        **{k: v["sha"] for k, v in info["models"].items() if k.startswith("intact-joint-")},
    }
    require(len(weights) == 6 and data["weights"] == weights, "Joint weights")
    require(set(data["scores"]) == set(weights), "Model list")
    results = {}
    for name, item in sorted(data["scores"].items()):
        x, a, b = restore(item, len(flags))
        record = main["models"][name]
        rules = record["rules"]
        crosscheck(x, indices, record)
        require(
            all(u == v or f & 4 for u, v, f in zip(a, b, flags, strict=True)), "Identical messages"
        )
        result = {
            key: describe(values, indices, rules)
            for key, values in (("archived", x), ("forward", a), ("reverse", b))
        }
        for label, left, right in [
            ("layout", "archived", "forward"),
            ("paired", "forward", "reverse"),
        ]:
            start, stop = result[left], result[right]
            shift = (
                differences(x, a, indices, flags, rules)
                if label == "layout"
                else differences(a, b, indices, flags, rules)
            )
            shift["deltaAP"] = stop["ap"] - start["ap"]
            shift["changedRanks"] = sum(
                p != q for p, q in zip(start["tagRanks"], stop["tagRanks"], strict=True)
            )
            result[label] = shift
        require(result["layout"]["maximum"] < 1e-6, "Layout control")
        results[name] = result
    return dict(exposure=counts, models=results)


def verify(out, base, write=False):
    data = json.loads(gzip.decompress((out / "ledger.json.gz").read_bytes()))
    require(data["design"] == sha(HOME / "TIE_DESIGN.md") == DESIGN, "Tie design")
    require(data["code"] == sha(HOME / "ties.py"), "Changed scoring code")
    require(
        data["main"] == sha(base / "rank_ledger.json.gz") and data["run"] == sha(base / "run.json"),
        "Changed main study",
    )
    ledger = json.loads(gzip.decompress((base / "rank_ledger.json.gz").read_bytes()))
    run = json.loads((base / "run.json").read_bytes())
    results = summarize(data, ledger, run)
    text = (json.dumps(results, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    payload = {"summary.json": text}
    digest = dict(
        ledger=sha(out / "ledger.json.gz"),
        summary=hashlib.sha256(text).hexdigest(),
        main=data["main"],
        run=data["run"],
        source=data["code"],
        design=data["design"],
    )
    payload["receipt.json"] = (json.dumps(digest, indent=2, sort_keys=True) + "\n").encode()
    for key, raw in payload.items():
        if write:
            (out / key).write_bytes(raw)
        require((out / key).read_bytes() == raw, key)
    print("Verified six joint models and original daily ranks.", results["exposure"])
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=HOME / "results")
    p.add_argument("--base", type=Path, default=SOURCE)
    p.add_argument(
        "--write", action="store_true", help="Regenerate just the arithmetic and receipt"
    )
    args = p.parse_args()
    verify(args.out, args.base, args.write)
