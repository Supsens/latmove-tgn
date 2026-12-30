"""Check the extension without neural libraries, replay code, network or source logs."""

import argparse
import gzip
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from research.atlas_external_history import verify as old  # noqa: E402
from research.atlas_unraveled import verify as main  # noqa: E402

PLAN = "28947127756c4b063f98030b055f4c3bf1dd5c48485a4ec5ec912c58284cec01"
OUTPUT = {"ledger.json.gz", "schedule.csv", "runs.csv", "patterns.csv", "summary.json"}
check = old.check
SITE = "unraveled"
N, P = 3448, 27


def digest(path):
    return old.sha(path.read_bytes())


def canonical(rows):
    return old.sha(json.dumps(sorted(rows), separators=(",", ":")).encode())


def schedules(folder, plan, bits):
    table = old.read_table(folder / "schedule.csv", ("site", "clock", "arm", "rate", "draw"))
    check(len(table) == 576, "mask count")
    previous = []
    start = 0
    for i, (count, tags) in enumerate(zip(plan["events"], plan["tags"], strict=True)):
        y = bits[start : start + count]
        start += count
        check(len(y) == count and y.count("1") == tags, "clock labels")
        if i < 9:
            for expected, _ in old.schedule_rows(SITE, i, y):
                key = tuple(str(expected[x]) for x in ("site", "clock", "arm", "rate", "draw"))
                observed = table.pop(key)
                old.compare(observed, expected, "prior mask")
                previous.append([*key[1:], observed["mask_sha256"]])
            continue
        check(tags == 0, "new clocks")
        for draw in old.DRAWS:
            indices = list(range(count))
            random.Random(f"atlas-external-history/{SITE}/{i}/{draw}/all").shuffle(indices)
            for rate in old.RATES:
                take = int(count * rate / 100 + 0.5)
                bits_set = sum(1 << (count - j - 1) for j in indices[:take])
                data = (bits_set << (-count % 8)).to_bytes((count + 7) // 8, "big")
                for arm in old.ARMS:
                    row = table.pop((SITE, str(i), arm, str(rate), str(draw)))
                    expected = dict(
                        site=SITE,
                        clock=i,
                        arm=arm,
                        rate=rate,
                        draw=draw,
                        warm=0,
                        targets=count,
                        tags=0,
                        writes=take,
                        tag_writes=0,
                        mask_sha256=old.sha(data),
                    )
                    old.compare(row, expected, "added clock")
    check(
        len(previous) == 432 and canonical(previous) == plan["prior_schedule_prefixes"],
        "prior masks",
    )
    check(start == N and not table, "complete plans")


def tier_agreement(rows, seed, rank):
    """Compare every descending tied score group to the fourteen-file transfer ledger."""
    totals = Counter()
    hits = Counter()
    for row in rows:
        score = float(row[f"auth-{seed}"])
        totals[score] += int(row["count"])
        hits[score] += int(row["label"]) * int(row["count"])
    labels = old.unpack(rank["labels"], N)
    ends = old.unpack(rank["ends"], N)
    flags = old.unpack(rank["flags"], N)
    first = 0
    for score in sorted(totals, reverse=True):
        stop = first + totals[score]
        check(ends.find("1", first) == stop - 1, "tier boundaries")
        check(labels.count("1", first, stop) == hits[score], "tier labels")
        decision = "1" if score >= old.CUTOFFS[str(seed)] else "0"
        check(flags[first:stop] == decision * totals[score], "tier decisions")
        first = stop
    check(first == N, "full ranks")


def verify(folder=HERE / "results"):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    check(digest(HERE / "design.json") == PLAN == receipt["protocol"], "design")
    plan = json.loads((HERE / "design.json").read_bytes())
    check(digest(Path(old.__file__)) == plan["history_verifier"], "history verifier")
    check(receipt["thresholds"] == old.CUTOFFS and set(receipt["outputs"]) == OUTPUT, "receipt")
    for name, hash_code in receipt["outputs"].items():
        check(digest(folder / name) == hash_code, name)
    transfer = HERE.parent / "results"
    check(digest(transfer / "receipt.json") == plan["transfer_receipt"], "transfer receipt")
    check(main.verify(transfer) == (138, N), "transfer study")
    cohorts = {r["cohort"]: r for r in main.read(transfer, "cohorts.csv")}
    for name, n, p in zip(plan["order"], plan["events"], plan["tags"], strict=True):
        row = cohorts.pop(name)
        check((int(row["events"]), int(row["tags"])) == (n, p), "cohort order")
    check(not cohorts, "all clocks")
    original = main.read(transfer, "scores.csv.gz")
    ledger = json.loads(gzip.decompress((folder / "ledger.json.gz").read_bytes()))
    schedules(folder, plan, old.unpack(ledger["labels"], N))
    reports = json.loads((folder / "summary.json").read_bytes())
    runs = old.read_table(folder / "runs.csv", ("site", "seed", "arm", "rate", "draw"))
    patterns = main.read(folder, "patterns.csv")
    check(all(r["site"] == SITE for r in patterns), "current fields")
    pairs = [("full", 100), ("disabled", 0)] + [(a, r) for r in old.RATES for a in old.ARMS]
    check([(r["arm"], r["rate"]) for r in reports] == pairs, "panel names")
    previous = []
    metrics = {}
    for seed in old.SEEDS:
        off = runs[SITE, str(seed), "disabled", "0", "0"]["scores_sha256"]
        for arm, rate in pairs:
            for draw in old.DRAWS if arm in old.ARMS else (0,):
                key = (seed, arm, rate, draw)
                fields = tuple(map(str, key))
                row = runs.pop((SITE, *fields))
                data = ledger["runs"].pop("/".join(fields))
                rank = data["rank"]
                values = old.rank_metrics(rank, N, P)
                if arm == "full":
                    tier_agreement(original, seed, rank)
                    full = values
                if arm == "disabled":
                    old.check_patterns(patterns, SITE, seed, rank, N, P)
                values.update(old.shifts(data["paired"], N, P, full, values))
                check(arm != "full" or values["changed"] == 0, "self comparison")
                check(len(bytes.fromhex(row["scores_sha256"])) == 32, "digest length")
                previous.append([*fields, row["prefix_sha256"]])
                old.compare(
                    row,
                    dict(
                        site=SITE,
                        seed=seed,
                        arm=arm,
                        rate=rate,
                        draw=draw,
                        **values,
                        scores_sha256=row["scores_sha256"],
                        disabled_sha256=off,
                        prefix_sha256=row["prefix_sha256"],
                    ),
                    "metrics and disabled controls",
                )
                metrics[key] = values
    check(not runs and not ledger["runs"] and len(metrics) == 150, "all runs")
    check(canonical(previous) == plan["prior_score_prefixes"], "prior scores")
    for report in reports:
        old.check_panel(report, metrics)
    return len(metrics), len(previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    total, prior = verify(parser.parse_args().folder)
    print(f"Verified {total} runs, {prior} prior score digests, and 576 schedules over 12 clocks.")
