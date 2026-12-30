"""Check the released evidence without NumPy, Torch, Polars, raw logs or replay code."""

import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
import random
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
OUTPUTS = {
    "runs.csv",
    "schedule.csv",
    "summary.json",
    "ledger.json.gz",
    "patterns.csv",
    "rba_tags.csv",
}
SEEDS = (42, 43, 44)
RATES = (1, 10)
DRAWS = range(1, 9)
ARMS = ("tagged", "matched", "uniform")
CLOCKS = {
    "synthetic": [(90000, 42300, 90000)],
    "unraveled": [
        (140, 0, 0),
        (191, 0, 0),
        (205, 0, 0),
        (123, 0, 0),
        (144, 0, 0),
        (77, 0, 0),
        (96, 0, 0),
        (107, 3, 0),
        (909, 24, 0),
    ],
    "rba": [(200001, 3, 0)],
}
TARGETS = {
    "synthetic": "Publisher malicious sign-in",
    "unraveled": "Lateral Movement stage",
    "rba": "Account takeover",
}
# SHA-256 of the three canonical bitmaps for each full-history archived run.
# Source: ../atlas_public/ranks.json.gz (auth entries, in training-seed order).
ARCHIVE = {
    "synthetic": [
        "516d81aeb59d7325e91460613621b575836057341501b64e21331de697ce9c2d",
        "2d0c00af065d66bca4561d5f554852e0ec05501a897f9f814ea9932342f17249",
        "a11e94faaa737da6ade7e8fab61f35a12890f61ded988da4955ac374cd666fed",
    ],
    "unraveled": [
        "789396ce8aac40ffa53fcca57ee818828d410fcc2ad75c2742577a967e41fd61",
        "813791f39e99c1efae847929b625f0403f1e7cacab4288d103dbbe598a262edd",
        "99451fa9b377e4ec08834917bb568a47659402b77ef113d63c96858ec75e6a34",
    ],
    "rba": [
        "f629275cd07bb163c550c20c387df966ccb4b8a07905908ddf413707860f9c65",
        "f987cf73dd175d221af6c68994383caba2f030183a496be2f2c7eb66370d1651",
        "e4dfc2fdf478ca909488f29056e73a0b946f9ec037ee34650e65ac395f83b82e",
    ],
}
CUTOFFS = {"42": 0.7447295784950256, "43": 0.5411739945411682, "44": 0.6024258136749268}


def check(ok, name):
    if not ok:
        raise ValueError(f"Inconsistent evidence: {name}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(value, n):
    packed = base64.b64decode(value, validate=True)
    check(len(packed) == (n + 7) // 8, "bitmap length")
    bits = f"{int.from_bytes(packed, 'big'):0{len(packed) * 8}b}"
    check("1" not in bits[n:], "padding")
    return bits[:n]


def rank_metrics(rank, n, p):
    """Each tag contributes precision at the bottom of its entire score group."""
    labels, ends, flags = (unpack(rank[k], n) for k in ("labels", "ends", "flags"))
    check(labels.count("1") == p and ends[-1] == "1", "rank labels or last group")
    alerts = flags.count("1")
    check("01" not in flags and (not alerts or ends[alerts - 1] == "1"), "split score tie")
    counts = []
    seen = 0
    tag = labels.find("1")
    while tag != -1:
        final = ends.index("1", tag) + 1
        group = labels.count("1", tag, final)
        seen += group
        counts.append(group * seen / final)
        tag = labels.find("1", final)
    return dict(ap=math.fsum(counts) / p, alerts=alerts, hits=labels[:alerts].count("1"))


def shifts(cells, n, p, full, current):
    """Recover all paired score and decision changes from a 2 x 2 x 2 x 5 table."""
    check(len(cells) == 40 and all(type(v) is int and v >= 0 for v in cells), "paired table")
    check(sum(cells) == n and sum(cells[20:]) == p, "paired labels")
    for offset in (0, 20):
        check(sum(cells[offset + 5 : offset + 8]) == 0, "gain without a rise")
        check(
            cells[offset + 10] + sum(cells[offset + 13 : offset + 15]) == 0,
            "loss without a drop",
        )
    both = sum(cells[15:20]) + sum(cells[35:])
    lost = sum(cells[10:15]) + sum(cells[30:35])
    gained = sum(cells[5:10]) + sum(cells[25:30])
    check(
        both + lost == full["alerts"] and sum(cells[30:]) == full["hits"],
        "original alerts",
    )
    check(
        both + gained == current["alerts"]
        and sum(cells[25:30]) + sum(cells[35:]) == current["hits"],
        "new alerts",
    )
    return dict(
        gained=gained,
        lost=lost,
        changed=n - sum(cells[::5]),
        large=sum(cells[2::5]) + sum(cells[4::5]),
        tags_lower=sum(cells[21::5]) + sum(cells[22::5]),
        tags_higher=sum(cells[23::5]) + sum(cells[24::5]),
        tags_large=sum(cells[22::5]) + sum(cells[24::5]),
    )


def schedule_rows(site, clock, labels):
    """Reconstruct schedules from chronological outcome bits and fixed quotas."""
    n, p, warm = CLOCKS[site][clock]
    check(len(labels) == n and labels.count("1") == p, "clock labels")
    tags = [i for i, x in enumerate(labels) if x == "1"]
    others = [i for i, x in enumerate(labels) if x == "0"]
    common = dict(site=site, clock=clock, warm=warm, targets=n, tags=p)
    for draw in DRAWS:
        prefix = f"atlas-external-history/{site}/{clock}/{draw}/"
        order = list(range(n))
        random.Random(prefix + "all").shuffle(order)
        background = others.copy()
        random.Random(prefix + ("others" if p else "all")).shuffle(background)
        for rate in RATES:
            take = math.floor(len(others) * rate / 100 + 0.5)
            arms = {
                "tagged": tags + background[:take],
                "matched": order[: p + take],
                "uniform": order[: math.floor(n * rate / 100 + 0.5)],
            }
            for arm, selected in arms.items():
                bits = bytearray((n + 7) // 8)
                for i in selected:
                    bits[i // 8] |= 128 >> (i % 8)
                row = dict(
                    **common,
                    arm=arm,
                    rate=rate,
                    draw=draw,
                    writes=len(selected),
                    tag_writes=sum(labels[i] == "1" for i in selected),
                    mask_sha256=sha(bits),
                )
                yield row, bool(tags and tags[0] in selected)


def check_patterns(patterns, site, seed, packed, n, p):
    """Compare every history-disabled score tier against the current-field table."""
    groups = {}
    for row in patterns:
        if row["site"] == site:
            tier = int(row[f"tier_{seed}"])
            count, hits = int(row["rows"]), int(row["tags"])
            check(count > 0 and 0 <= hits <= count, "pattern size")
            group = groups.setdefault(tier, [0, 0])
            group[0] += count
            group[1] += hits
    ends = unpack(packed["ends"], n)
    labels = unpack(packed["labels"], n)
    check(len(groups) == ends.count("1") and labels.count("1") == p, "current score tiers")
    start = 0
    for tier in range(1, len(groups) + 1):
        count, hits = groups[tier]
        stop = start + count
        check(
            ends.find("1", start) + 1 == stop and labels.count("1", start, stop) == hits,
            "current score tier membership",
        )
        start = stop
    check(start == n, "pattern total")


def check_rare(rare, key, packed, written):
    seed, arm, rate, draw = key
    labels = unpack(packed["labels"], 200001)
    ends = unpack(packed["ends"], 200001)
    tag = labels.find("1")
    ranked = []
    while tag != -1:
        ranked.append((ends.rfind("1", 0, tag) + 2, ends.find("1", tag) + 1))
        tag = labels.find("1", tag + 1)
    reported = []
    for number in range(1, 4):
        row = rare.pop(tuple(map(str, (seed, arm, rate, draw, number))))
        prior = (int(row["prior_tag"]), int(row["gap"]))
        check(prior == ((1, 55) if number == 2 and written else (0, 0)), "RBA source history")
        reported.append((int(row["first"]), int(row["last"])))
    check(sorted(reported) == ranked, "RBA tie bounds")


def deletion(last, omit):
    """Remove one target and its score. Keep all other scores and histories fixed."""
    kept = [rank for i, rank in enumerate(last) if i != omit]
    terms = [sum(q <= rank for q in kept) / (rank - int(last[omit] <= rank)) for rank in kept]
    return mean(terms)


def show_rare(folder):
    table = read_table(folder / "rba_tags.csv", ("seed", "arm", "rate", "draw", "tag"))
    by_arm = {}
    for seed, arm, rate, draw, tag in table:
        if tag == "1":
            last = [int(table[seed, arm, rate, draw, str(i)]["last"]) for i in (1, 2, 3)]
            scores = by_arm.setdefault((arm, rate), [[], [], []])
            for i in range(3):
                scores[i].append(deletion(last, i))
    print("RBA mean AP after dropping the indicated target from evaluation only")
    print("arm,rate,omit_1,omit_2,omit_3")
    for (arm, rate), scores in by_arm.items():
        print(arm, rate, *(f"{mean(v):.9f}" for v in scores), sep=",")


def read_table(path, keys):
    with path.open(encoding="utf-8", newline="") as file:
        data = {}
        for row in csv.DictReader(file):
            key = tuple(row[k] for k in keys)
            check(key not in data, "duplicate table key")
            data[key] = row
        return data


def compare(record, expected, field):
    check(record.keys() == expected.keys(), f"{field} columns")
    for k, v in expected.items():
        if isinstance(v, float):
            check(math.isclose(float(record[k]), v, rel_tol=1e-12, abs_tol=1e-15), f"{field} {k}")
        else:
            check(str(record[k]) == str(v), f"{field} {k}")


def check_panel(report, metrics):
    arm, rate = report["arm"], report["rate"]
    observed = {
        (seed, draw): row for (seed, a, r, draw), row in metrics.items() if a == arm and r == rate
    }
    ap = [row["ap"] for row in observed.values()]
    original = [
        row["ap"] - metrics[seed, "full", 100, 0]["ap"] for (seed, _), row in observed.items()
    ]
    summary = dict(
        arm=arm,
        rate=rate,
        runs=len(ap),
        ap=mean(ap),
        minAP=min(ap),
        maxAP=max(ap),
        deltaFull=mean(original),
        aboveFull=sum(d > 0 for d in original),
        belowFull=sum(d < 0 for d in original),
    )
    for k in ("alerts", "hits", "changed", "large", "tags_lower", "tags_higher", "tags_large"):
        summary[k] = mean(row[k] for row in observed.values())
    if arm == "tagged":
        diff = [
            row["ap"] - metrics[seed, "matched", rate, draw]["ap"]
            for (seed, draw), row in observed.items()
        ]
        summary.update(
            deltaMatched=mean(diff),
            minDeltaMatched=min(diff),
            maxDeltaMatched=max(diff),
            aboveMatched=sum(d > 0 for d in diff),
            belowMatched=sum(d < 0 for d in diff),
        )
    compare(report, summary, "summary")


def verify(folder=HERE / "results", inputs=False):
    audit = json.loads((folder / "receipt.json").read_bytes())
    check(set(audit["outputs"]) == OUTPUTS and audit["thresholds"] == CUTOFFS, "receipt")
    for name, expected in audit["outputs"].items():
        check(sha((folder / name).read_bytes()) == expected, name)
    if inputs:
        root = HERE.parents[1]
        for source, expected in audit["inputs"].items():
            path = (root / source).resolve()
            check(path.is_relative_to(root) and sha(path.read_bytes()) == expected, source)
    ledger = json.loads(gzip.decompress((folder / "ledger.json.gz").read_bytes()))
    panels = json.loads((folder / "summary.json").read_bytes())["sites"]
    check(set(ledger) == set(CLOCKS) and [s["site"] for s in panels] == list(CLOCKS), "sites")
    schedule = read_table(folder / "schedule.csv", ("site", "clock", "arm", "rate", "draw"))
    runs = read_table(folder / "runs.csv", ("site", "seed", "arm", "rate", "draw"))
    rare = read_table(folder / "rba_tags.csv", ("seed", "arm", "rate", "draw", "tag"))
    first_tag = {("full", 100, 0): True, ("disabled", 0, 0): False}
    with (folder / "patterns.csv").open(encoding="utf-8", newline="") as file:
        patterns = list(csv.DictReader(file))
    check({r["site"] for r in patterns} == set(CLOCKS), "pattern sites")
    sizes = (len(runs), len(schedule))
    expected_arms = [("full", 100), ("disabled", 0)] + [(a, r) for r in RATES for a in ARMS]
    for panel in panels:
        site = panel["site"]
        clocks = CLOCKS[site]
        n, p, warm = (sum(values) for values in zip(*clocks, strict=True))
        check(
            (panel["events"], panel["tags"], panel["warm"], panel["clocks"], panel["target"])
            == (n, p, warm, len(clocks), TARGETS[site]),
            "population",
        )
        check([(a["arm"], a["rate"]) for a in panel["arms"]] == expected_arms, "arms")
        labels = unpack(ledger[site]["labels"], n)
        offset = 0
        for i, (count, _, _) in enumerate(clocks):
            for row, written in schedule_rows(site, i, labels[offset : offset + count]):
                key = tuple(str(row[k]) for k in ("site", "clock", "arm", "rate", "draw"))
                compare(schedule.pop(key), row, "schedule")
                if site == "rba":
                    first_tag[row["arm"], row["rate"], row["draw"]] = written
            offset += count
        metrics = {}
        for seed, archived in zip(SEEDS, ARCHIVE[site], strict=True):
            disabled = runs[site, str(seed), "disabled", "0", "0"]["scores_sha256"]
            for arm, rate in expected_arms:
                for draw in DRAWS if arm in ARMS else (0,):
                    key = (seed, arm, rate, draw)
                    name = "/".join(map(str, key))
                    packed = ledger[site]["runs"].pop(name)
                    row = runs.pop((site, *map(str, key)))
                    computed = rank_metrics(packed["rank"], n, p)
                    if arm == "full":
                        canonical = json.dumps(
                            packed["rank"], sort_keys=True, separators=(",", ":")
                        )
                        check(sha(canonical.encode()) == archived, "original transfer ranking")
                        full = computed
                    if arm == "disabled":
                        check_patterns(patterns, site, seed, packed["rank"], n, p)
                    if site == "rba":
                        check_rare(rare, key, packed["rank"], first_tag[arm, rate, draw])
                    computed.update(shifts(packed["paired"], n, p, full, computed))
                    check(arm != "full" or computed["changed"] == 0, "full self-comparison")
                    check(len(bytes.fromhex(row["scores_sha256"])) == 32, "score digest")
                    compare(
                        row,
                        dict(
                            site=site,
                            seed=seed,
                            arm=arm,
                            rate=rate,
                            draw=draw,
                            **computed,
                            scores_sha256=row["scores_sha256"],
                            disabled_sha256=disabled,
                        ),
                        name,
                    )
                    metrics[key] = computed
        check(not ledger[site]["runs"], "extra ledger records")
        for report in panel["arms"]:
            check_panel(report, metrics)
    check(not schedule and not runs and not rare, "extra rows")
    return sizes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    parser.add_argument("--inputs", action="store_true")
    parser.add_argument("--show-rba", action="store_true")
    args = parser.parse_args()
    count, schedules = verify(args.folder, args.inputs)
    print(f"Verified {count} runs and {schedules} write schedules across three separate targets.")
    if args.show_rba:
        show_rare(args.folder)
