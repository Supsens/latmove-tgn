"""Conditional credit on fixed queues and a staged sparse replay. Standard library only."""

# ruff: noqa: E402
import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import struct
import sys
from collections import defaultdict
from fractions import Fraction
from itertools import accumulate
from pathlib import Path

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME.parent / "atlas_replication"
sys.path[:0] = [str(ARCHIVE), str(HOME.parent / "atlas_decoder")]
import decoder
import generation

PROTOCOL = "a1a74938830331124baa3d5df978eabd06c61ed5adc6f99d2399b6480af64326"
RECEIPT = "c0b51390e5307afcc1b197e911d47758dbba413fe1d17626ff9b860b99de716b"
METHODS = ("linkage_tgn", "linkage")
STAGES = ("full", "credit", "filter", "refresh", "sparse")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def distribution(counts, size=30):
    """Integer coefficients of the generating polynomial."""
    mass = [1]
    for c in counts:
        require(0 <= c <= size, "Family size")
        terms = [0] * (1 + len(mass))
        for n, w in enumerate(mass):
            terms[n] += w * (size - c)
            terms[n + 1] += w * c
        mass = terms
    return mass


def optimum(groups, cap, any_hit):
    """One best partial solution per exact spent cost, with its witness."""
    frontier = {0: (int(any_hit), ())}
    for lengths in groups:
        prefix = list(accumulate(sorted(lengths), initial=0))
        best = {}
        for spent, (objective, choices) in frontier.items():
            for c, cost in enumerate(prefix):
                total = spent + cost
                if total > cap:
                    break
                value = objective * (len(lengths) - c) if any_hit else objective + c
                if total not in best or (
                    value < best[total][0] if any_hit else value > best[total][0]
                ):
                    best[total] = (value, (*choices, c))
        frontier = best
    choose = min if any_hit else max
    return choose(frontier.values(), key=lambda x: x[0])


def bounds(version, draw, costs, budget):
    groups = costs if budget == 80 else [[1] * 30 for _ in range(4)]
    best, w1 = optimum(groups, budget, False)
    miss, w2 = optimum(groups, budget, True)
    if budget == 20:
        require(best == 20 and miss == 10 * 30**3, "Twenty-slot bound")
    return dict(
        fixture=version,
        draw=draw,
        budget=budget,
        best_references=best,
        least_zero_assignments=miss,
        best_mean=best / 30,
        best_any=1 - miss / 30**4,
        mean_witness=" ".join(map(str, w1)),
        any_witness=" ".join(map(str, w2)),
    )


class Pool(decoder.Inventory):
    def describe(self, path, nodes):
        super().describe(path, nodes)
        self.ties[path] = (self.ties[path], decoder.digest(path))


def pool(stream):
    return Pool(
        {
            i: decoder.Observation(
                e.timestamp,
                e.source_host,
                e.destination_host,
                e.authentication_type,
                e.logon_type,
                "",
            )
            for i, e in stream.items()
        }
    )


def scores(record, stream):
    raw = base64.b64decode(record["scores"], validate=True)
    return dict(zip(stream, struct.unpack(f"<{len(stream)}f", raw), strict=True))


def queues(inventory, risks, models):
    matrix = inventory.matrix(risks)
    return {
        m: sorted(inventory.paths, key=lambda p: -decoder.margin(models[m], matrix[p]))
        for m in METHODS
    }


def prefix(queue, budget):
    out = []
    spent = 0
    for p in queue:
        spent += 1 if budget == 20 else len(p)
        if spent > budget:
            break
        out.append(p)
    return out


def measure(meta, orders, ref, keep, families):
    row = dict(**meta)
    for stage, queue in zip(STAGES, orders, strict=True):
        reviewed = prefix(queue, meta["budget"])
        truth = ref if stage == "full" else keep
        hits = len(set(reviewed).intersection(truth))
        row[stage + "_hits"] = hits
        row[stage + "_reviews"] = len(reviewed)
        row[stage + "_reads"] = sum(map(len, reviewed))
        if stage == "credit":
            counts = []
            for family in families:
                count = sum(ref.get(p) == family for p in reviewed)
                row["covered_" + family] = count
                row["credited_" + family] = sum(keep.get(p) == family for p in reviewed)
                counts.append(count)
            mass = distribution(counts)
            require(
                sum(counts) == row["full_hits"] and sum(mass) == 30**4 and mass[hits] > 0,
                "Conditional population",
            )
            row.update({f"assignments_{i}": n for i, n in enumerate(mass)})
    return row


def evaluate(version, history, record):
    j = record["draw"]
    metadata, full, sparse = generation.reproduce(version, j, history["offset"])
    require(all(metadata[k] == record[k] for k in metadata), "Source or selection drift")
    all_paths, retained = pool(full), pool(sparse)
    families = sorted(record["keep"])
    references = defaultdict(list)
    for i, event in full.items():
        if event.is_malicious:
            references[event.path_id].append(i)
    ref = {tuple(path): full[path[0]].technique for path in references.values()}
    keep = {p: f for p, f in ref.items() if full[p[0]].path_id == record["keep"][f]}
    costs = [[len(p) for p, f in ref.items() if f == g] for g in families]
    require(len(keep) == 4 and len(costs) == 4 and all(len(g) == 30 for g in costs), "References")
    survivors = set(retained.paths)
    require(
        {p for p in all_paths.paths if all(i in sparse for i in p)} == survivors,
        "Different sparse proposals",
    )
    require(set(ref) <= set(all_paths.paths) and set(keep) <= survivors, "Missed proposal")
    limits = [bounds(version, j, costs, k) for k in (20, 80)]
    observations = []
    for seed in ("42", "43", "44"):
        models = history["fits"][seed]["models"]
        old, new = (record[d]["seeds"][seed] for d in ("full", "sparse"))
        initial = scores(old, full)
        q = queues(all_paths, initial, models)
        u = queues(retained, initial, models)
        r = queues(retained, scores(new, sparse), models)
        require(u["linkage"] == r["linkage"], "Risk-free order")
        for method in METHODS:
            require(
                decoder.digest(q[method]) == old["orders"][method]
                and decoder.digest(r[method]) == new["orders"][method],
                "Archived rank",
            )
            filtered = [p for p in q[method] if p in survivors]
            orders = [q[method], q[method], filtered, u[method], r[method]]
            for k in (20, 80):
                fields = dict(fixture=version, draw=j, seed=seed, method=method, budget=k)
                observations.append(measure(fields, orders, ref, keep, families))
    return observations, limits


def aggregate(rows, limits):
    tables = defaultdict(list)
    for r in rows:
        tables[r["fixture"], r["method"], r["budget"]].append(r)
    stage_table = []
    probability_table = []
    for (v, m, k), sample in sorted(tables.items()):
        require(len(sample) == 150, "Draw balance")
        header = dict(fixture=v, method=m, budget=k, draws=50)
        n = len(sample)
        last = 0
        for stage in STAGES:
            hits = [r[stage + "_hits"] for r in sample]
            h = sum(hits)
            stage_table.append(
                dict(
                    **header,
                    stage=stage,
                    mean=h / n,
                    recall=h / (n * (120 if stage == "full" else 4)),
                    zero=hits.count(0) / n,
                    zero_runs=hits.count(0),
                    reviews=sum(r[stage + "_reviews"] for r in sample) / n,
                    reads=sum(r[stage + "_reads"] for r in sample) / n,
                    delta=(h - last) / n if stage != "full" else "",
                )
            )
            last = h
        numerators = [sum(r[f"assignments_{j}"] for r in sample) for j in range(5)]
        probabilities = [Fraction(w, n * 30**4) for w in numerators]
        expectation = sum(p * i for i, p in enumerate(probabilities))
        require(
            expectation == Fraction(sum(r["full_hits"] for r in sample), 30 * n), "Mean identity"
        )
        b = [r for r in limits if r["fixture"] == v and r["budget"] == k]
        probability_table.append(
            dict(
                **header,
                expected=float(expectation),
                recall=float(expectation / 4),
                any_hit=float(1 - probabilities[0]),
                **{f"p{i}": float(p) for i, p in enumerate(probabilities)},
                best_mean=sum(r["best_references"] for r in b) / (30 * len(b)),
                best_any=1 - sum(r["least_zero_assignments"] for r in b) / (30**4 * len(b)),
            )
        )
    return stage_table, probability_table


def csv_data(rows):
    s = io.StringIO(newline="")
    writer = csv.DictWriter(s, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return s.getvalue().encode()


def run(out):
    source = ARCHIVE / "results"
    require(not out.exists(), "Choose a new directory")
    require(
        sha(HOME / "PROTOCOL.md") == PROTOCOL == (HOME / "PROTOCOL.sha256").read_text().split()[0],
        "Protocol",
    )
    require(sha(source / "receipt.json") == RECEIPT, "Replication receipt")
    pins = json.loads((source / "receipt.json").read_bytes())
    for key in ("ledger.json.gz", "fits.csv"):
        require(sha(source / key) == pins["outputs"][key], key)
    ledger = json.loads(gzip.decompress((source / "ledger.json.gz").read_bytes()))
    require(sha(Path(decoder.__file__)) == ledger["definition"]["decoder"], "Decoder")
    fits = {}
    with (source / "fits.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            fits[row["fixture"], int(row["draw"]), row["seed"], row["density"]] = row
    rows, limits = [], []
    for v in ("v1", "v2"):
        for d in ledger["draws"][v]:
            sample, b = evaluate(v, ledger["definition"]["histories"][v], d)
            for r in sample:
                for density in ("full", "sparse"):
                    old = fits[v, r["draw"], r["seed"], density]
                    for name, source_key in [
                        ("hits", "hits"),
                        ("reviews", "reviews"),
                        ("reads", "steps"),
                    ]:
                        key = f"{r['method']}_{source_key}{r['budget']}"
                        require(
                            r[density + "_" + name] == int(old[key]), "Different replication result"
                        )
            rows.extend(sample)
            limits.extend(b)
        print(v, "rankings and controls complete", flush=True)
    stages, law = aggregate(rows, limits)
    items = {
        "fits.csv.gz": gzip.compress(csv_data(rows), mtime=0),
        "bounds.csv": csv_data(limits),
        "stages.csv": csv_data(stages),
        "assignment.csv": csv_data(law),
    }
    out.mkdir(parents=True)
    for file, data in items.items():
        (out / file).write_bytes(data)
    receipt = dict(
        protocol=PROTOCOL,
        replication=RECEIPT,
        source=sha(Path(__file__)),
        generator=sha(Path(generation.__file__)),
        outputs={k: sha(out / k) for k in items},
    )
    (out / "receipt.json").write_bytes(
        (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HOME / "results")
    run(parser.parse_args().out)
