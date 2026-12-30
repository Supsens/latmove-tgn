"""Post hoc splice sensitivity using the frozen study ledger and fit rows only."""

import argparse
import csv
import gzip
import io
import json
import random
from collections import defaultdict
from operator import itemgetter
from pathlib import Path

if __package__:
    from .generation import ORIGINAL, generate, hash_bytes, seed_for
else:
    from generation import ORIGINAL, generate, hash_bytes, seed_for

RESULTS = Path(__file__).resolve().parent / "results"
RECEIPT = "c0b51390e5307afcc1b197e911d47758dbba413fe1d17626ff9b860b99de716b"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def crossings(version, seed, pin):
    rows, _hash = generate(version, seed)
    require(_hash == pin, "Fresh or original CSV changed")
    left = {e.scenario_id for e in rows if e.timestamp < 147600}
    right = {e.scenario_id for e in rows if e.timestamp >= 147600}
    shared = left & right
    require(not any(e.is_malicious for e in rows if e.scenario_id in shared), "Split reference")
    return len(shared)


def summarize(version, counts, fits):
    def hits(method, budget, density, ids):
        field = f"{method}_hits{budget}"
        return [sum(int(r[field]) for r in fits[j, density]) for j in ids]

    for split in (False, True):
        ids = [k for k, c in counts.items() if bool(c) == split]
        n = len(ids)
        rng = random.Random(seed_for(version, f"boundary/{int(split)}/bootstrap"))
        selectors = [itemgetter(*(rng.randrange(n) for _ in range(n))) for _ in range(20000)]
        for density in ("full", "sparse"):
            for budget in (20, 80):
                a = hits("linkage_tgn", budget, density, ids)
                b = hits("linkage", budget, density, ids)
                deltas = [x - y for x, y in zip(a, b, strict=True)]
                boot = sorted(sum(s(deltas)) for s in selectors)
                yield dict(
                    fixture=version,
                    density=density,
                    budget=budget,
                    group="straddling" if split else "none",
                    draws=n,
                    split_scenarios=sum(counts[j] for j in ids),
                    linkage_tgn=sum(a) / (3 * n),
                    linkage=sum(b) / (3 * n),
                    delta=sum(deltas) / (3 * n),
                    lower=boot[499] / (3 * n),
                    upper=boot[19499] / (3 * n),
                    wins=sum(d > 0 for d in deltas),
                    ties=deltas.count(0),
                    losses=sum(d < 0 for d in deltas),
                )


def rows():
    receipt = (RESULTS / "receipt.json").read_bytes()
    require(hash_bytes(receipt) == RECEIPT, "Original receipt changed")
    manifest = json.loads(receipt)
    for filename in ("ledger.json.gz", "fits.csv"):
        actual = hash_bytes((RESULTS / filename).read_bytes())
        require(actual == manifest["outputs"][filename], filename)
    draws = json.loads(gzip.decompress((RESULTS / "ledger.json.gz").read_bytes()))["draws"]
    fits = defaultdict(lambda: defaultdict(list))
    with (RESULTS / "fits.csv").open(newline="") as handle:
        for r in csv.DictReader(handle):
            fits[r["fixture"]][int(r["draw"]), r["density"]].append(r)
    for version in ORIGINAL:
        require(crossings(version, *ORIGINAL[version]) == 0, "Original history cut")
        counts = {}
        for record in draws[version]:
            j = record["draw"]
            seed = seed_for(version, f"{j}/future")
            require(str(seed) == record["generator"], "Generator seed")
            counts[j] = crossings(version, seed, record["csv_sha256"])
            for density in ("full", "sparse"):
                require(
                    [r["seed"] for r in fits[version][j, density]] == ["42", "43", "44"],
                    "Fit membership",
                )
        require(list(counts) == list(range(1, 51)), "Draw membership")
        yield from summarize(version, counts, fits[version])


def render():
    data = list(rows())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(data[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    return buf.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write supplemental boundary.csv")
    destination = RESULTS / "boundary.csv"
    data = render()
    if parser.parse_args().write:
        destination.write_bytes(data)
    require(data == destination.read_bytes(), "Supplementary results differ")
    print("Post hoc boundary sensitivity verified.", hash_bytes(data))
