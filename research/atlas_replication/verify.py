"""Independent standard-library reconstruction from frozen scores and generated inputs."""

import argparse
import base64
import csv
import gzip
import json
import math
import random
import struct
from collections import defaultdict
from itertools import pairwise
from operator import itemgetter
from pathlib import Path

if __package__:
    from .generation import ORIGINAL, generate, hash_bytes, reproduce, seed_for
else:
    from generation import ORIGINAL, generate, hash_bytes, reproduce, seed_for

HERE = Path(__file__).resolve().parent
PROTOCOL = "5814443b9aab96e33c3b7494fe6e5a09616b8e43064bedd0b2f3d6126dca264b"
HISTORY = {
    "v1": "1a84162a7aca66e0868023f1634db5b0a2668a5e312296fb4701419f2bf5555d",
    "v2": "828c5565ef2a220d3b2d5b102d0725849f0d8892036ad32dd889b7b8fbeceda6",
}
SEEDS = ("42", "43", "44")
METHODS = ("linkage_tgn", "linkage", "closed_types_gap", "gap", "peak")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(obj):
    return hash_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def same_type(a, b):
    return (a.authentication_type, a.logon_type) == (b.authentication_type, b.logon_type)


def features(events, path, touch):
    edges = [events[i] for i in path]
    joints = list(pairwise(edges))
    gaps = [b.timestamp - a.timestamp for a, b in joints]
    counts = [
        sum(a.timestamp < e.timestamp < b.timestamp for e in touch[a.destination_host])
        for a, b in joints
    ]
    first, last = edges[0], edges[-1]
    nodes = {first.source_host, *(e.destination_host for e in edges)}
    require(len(nodes) == len(path) + 1, "Host cycle")
    left = [
        (e, first)
        for e in touch[first.source_host]
        if e.source_host not in nodes and 0 < first.timestamp - e.timestamp <= 1800
    ]
    right = [
        (last, e)
        for e in touch[last.destination_host]
        if e.destination_host not in nodes and 0 < e.timestamp - last.timestamp <= 1800
    ]
    return dict(
        log_gap=math.fsum(map(math.log1p, gaps)) / len(joints),
        log_relay_competition=math.fsum(map(math.log1p, counts)) / len(joints),
        log_extensions=math.log1p(len(left) + len(right)),
        same_types=sum(same_type(a, b) for a, b in joints) / len(joints),
        log_type_extensions=math.log1p(sum(same_type(a, b) for a, b in left + right)),
    )


def margin(model, values):
    return model["intercept"] + math.fsum(
        t["weight"] * ((values[k] - t["mean"]) / t["scale"]) for k, t in model["terms"].items()
    )


class Inventory:
    """Collect prefixes by terminal instead of growing paths from each origin."""

    def __init__(self, events):
        self.events = events
        by_host = defaultdict(list)
        refs = defaultdict(list)
        pending = defaultdict(list)
        paths = []
        last = -1
        for i, e in events.items():
            require(
                last <= e.timestamp and 147600 <= e.timestamp < 172800, "Future not chronological"
            )
            last = e.timestamp
            a, b = e.source_host, e.destination_host
            require(a != b, "Unexpected self-loop")
            by_host[a].append(e)
            by_host[b].append(e)
            for prefix in pending[a]:
                if len(prefix) == 5 or not 0 < e.timestamp - events[prefix[-1]].timestamp <= 1800:
                    continue
                if any(events[j].source_host == b for j in prefix):
                    continue
                path = (*prefix, i)
                pending[b].append(path)
                paths.append(path)
            pending[b].append((i,))
            if e.is_malicious:
                refs[e.path_id].append(i)
                require(int(e.path_order) == len(refs[e.path_id]), "Reference order")
        self.refs = {tuple(ids) for ids in refs.values()}
        self.base = {p: features(events, p, by_host) for p in paths}
        signature = {
            i: [e.timestamp, e.source_host, e.destination_host, e.authentication_type, e.logon_type]
            for i, e in events.items()
        }
        keys = {p: (digest([signature[i] for i in p]), digest(p)) for p in paths}
        self.dup = len(paths) - len({key[0] for key in keys.values()})
        self.ordered = sorted(paths, key=keys.get)
        self.gaps = {
            p: (events[p[-1]].timestamp - events[p[0]].timestamp) / (len(p) - 1) for p in paths
        }
        self.closed = {
            p: (2 if x["same_types"] < 1 else int(x["log_type_extensions"] > 0), self.gaps[p])
            for p, x in self.base.items()
        }
        self.control = {
            "gap": sorted(self.ordered, key=self.gaps.get),
            "closed_types_gap": sorted(self.ordered, key=self.closed.get),
        }

    def ranked(self, scores, models):
        log = {i: math.log(max(s, 1e-12)) for i, s in scores.items()}
        peak, passive, full = {}, {}, {}
        for p, base in self.base.items():
            peak[p] = max(scores[i] for i in p)
            values = dict(
                base, peak_risk=peak[p], mean_log_risk=math.fsum(log[i] for i in p) / len(p)
            )
            passive[p] = margin(models["linkage"], values)
            full[p] = margin(models["linkage_tgn"], values)
        orders = dict(self.control)
        for name, values in [("peak", peak), ("linkage", passive), ("linkage_tgn", full)]:
            orders[name] = sorted(self.ordered, key=values.get, reverse=True)
        return orders


def assess(setup, number, density, events, record, frozen):
    inventory = Inventory(events)
    refs = inventory.refs
    n = len(events)
    paths = set(inventory.ordered)
    require(
        len(refs) == (120 if density == "full" else 4)
        and record["ids"] == digest(list(events))
        and record["events"] == n
        and record["candidates"] == len(paths)
        and record["duplicates"] == inventory.dup
        and set(record["seeds"]) == set(SEEDS),
        f"Invalid inventory {setup} {number} {density}",
    )
    positives = {i for p in refs for i in p}
    for seed in SEEDS:
        data = record["seeds"][seed]
        values = struct.unpack(f"<{n}f", base64.b64decode(data["scores"], validate=True))
        require(all(0 <= s <= 1 for s in values), "Invalid score")
        scores = dict(zip(events, values, strict=True))
        fit = frozen["fits"][seed]
        queues = inventory.ranked(scores, fit["models"])
        require(
            data["orders"] == {k: digest(q) for k, q in queues.items()},
            f"Changed order {setup} {number} {density} {seed}",
        )
        rule = fit["rule"]
        cut = rule["threshold"]
        strict = rule["threshold_semantics"] == "strict"
        alerts = {i for i, s in scores.items() if (s > cut if strict else s >= cut)}
        row = dict(
            fixture=setup,
            draw=number,
            density=density,
            seed=seed,
            events=n,
            positives=len(positives),
            references=len(refs),
            proposals=len(paths),
            generated=len(paths & refs),
            duplicates=inventory.dup,
            alerts=len(alerts),
            tp=len(alerts.intersection(positives)),
            detected=sum(any(i in alerts for i in p) for p in refs),
            complete=sum(all(i in alerts for i in p) for p in refs),
            ceiling20=min(20, len(paths & refs)),
            any_alert_ceiling20=min(20, sum(any(i in alerts for i in p) for p in paths & refs)),
            all_alert_ceiling20=min(20, sum(all(i in alerts for i in p) for p in paths & refs)),
            uniform20=min(len(paths), 20) * len(paths & refs) / len(paths),
        )
        for k, q in queues.items():
            count = 0
            while count < len(q) and sum(map(len, q[: count + 1])) <= 80:
                count += 1
            for budget, selected in [(20, q[:20]), (80, q[:count])]:
                row[f"{k}_hits{budget}"] = sum(p in refs for p in selected)
                row[f"{k}_reviews{budget}"] = len(selected)
                row[f"{k}_steps{budget}"] = sum(map(len, selected))
        yield row


def draws_for(ledger, version, partial=False):
    definition = ledger["definition"]
    require(
        definition["protocol"] == PROTOCOL
        and definition["frozen"]
        == "f72f2c90d239531d47e148e5dfc79ce5ae27a8af9b8998b54c873f74d5cb268e"
        and definition["generator"]
        == "1c4fe74bc31179f6a15d13af144a1e50143ce9321f62f57091ed31eefdbbe40b"
        and definition["decoder"]
        == "dd28665a526a4ddf9068f85f6877395f63fedf7f3c1ddad3b47e148b2978728c",
        "Unregistered protocol or input",
    )
    frozen = definition["histories"][version]
    require(digest(frozen) == HISTORY[version], "Checkpoint, rule, scaler or ranking model drift")
    original, pin = ORIGINAL[version]
    rows, identity = generate(version, original)
    offset = sum(e.timestamp < 147600 for e in rows)
    require(pin == identity and offset == frozen["offset"], "Original simulation")
    draws = ledger["draws"][version]
    require(len(draws) == 50 or partial, "Missing future")
    for number, record in enumerate(draws, 1):
        meta, full, sparse = reproduce(version, number, offset)
        require(
            record["draw"] == number and all(record[k] == v for k, v in meta.items()),
            "Generator or selection differs",
        )
        for density, stream in [("full", full), ("sparse", sparse)]:
            yield from assess(version, number, density, stream, record[density], frozen)


def summaries(version, groups):
    rng = random.Random(seed_for(version, "bootstrap"))
    # Each getter selects complete draws. Use integers until the final division by
    # 50 futures and three fit seeds to avoid breaking paired ties by roundoff.
    resample = [itemgetter(*(rng.randrange(50) for _ in range(50))) for _ in range(20000)]

    def interval(v):
        samples = sorted(sum(selector(v)) for selector in resample)
        return dict(lower=samples[499] / 150, upper=samples[19499] / 150)

    for density in ("full", "sparse"):
        group = groups[density]
        require(len(group) == 150, "Missing fits")
        shared = (
            "events",
            "positives",
            "references",
            "proposals",
            "generated",
            "duplicates",
            "alerts",
            "tp",
            "detected",
            "complete",
            "ceiling20",
            "any_alert_ceiling20",
            "all_alert_ceiling20",
            "uniform20",
        )
        proposal_counts = [r["proposals"] for r in group]
        yield (
            "coverage",
            dict(
                fixture=version,
                density=density,
                draws=50,
                fits=150,
                **{k: math.fsum(r[k] for r in group) / 150 for k in shared},
                min_proposals=min(proposal_counts),
                max_proposals=max(proposal_counts),
                no_detected=sum(r["detected"] == 0 for r in group),
                no_complete=sum(r["complete"] == 0 for r in group),
            ),
        )
        for budget in (20, 80):
            meta = dict(fixture=version, density=density, budget=budget, draws=50)
            by_model = {}
            for method in METHODS:
                hits = [r[f"{method}_hits{budget}"] for r in group]
                draws = [sum(hits[k : k + 3]) for k in range(0, len(hits), 3)]
                by_model[method] = draws
                yield (
                    "means",
                    dict(
                        **meta,
                        method=method,
                        mean=sum(hits) / 150,
                        **interval(draws),
                        reviews=sum(r[f"{method}_reviews{budget}"] for r in group) / 150,
                        steps=sum(r[f"{method}_steps{budget}"] for r in group) / 150,
                        recall=sum(hits) / sum(r["references"] for r in group),
                        zero_fits=hits.count(0),
                        any_hit=1 - hits.count(0) / 150,
                        zero_draws=draws.count(0),
                    ),
                )
            pairs = [(METHODS[0], m) for m in METHODS[1:]] + [(METHODS[1], METHODS[2])]
            for a, b in pairs:
                d = [u - v for u, v in zip(by_model[a], by_model[b], strict=True)]
                yield (
                    "paired",
                    dict(
                        **meta,
                        left=a,
                        right=b,
                        delta=sum(d) / 150,
                        **interval(d),
                        wins=sum(x > 0 for x in d),
                        ties=d.count(0),
                        losses=sum(x < 0 for x in d),
                    ),
                )


def verify(folder):
    manifest = json.loads((folder / "receipt.json").read_bytes())
    names = ("fits", "coverage", "means", "paired")
    require(manifest["protocol"] == PROTOCOL, "Protocol mismatch")
    require(
        set(manifest["outputs"]) == {"ledger.json.gz", *(n + ".csv" for n in names)}, "Inventory"
    )
    for filename, pin in manifest["outputs"].items():
        require(hash_bytes((folder / filename).read_bytes()) == pin, filename)
    ledger = json.loads(gzip.decompress((folder / "ledger.json.gz").read_bytes()))
    require(manifest["sources"]["replay.py"] == ledger["definition"]["replay"], "Replay source")
    tables = {}
    order = ("fixture", "draw", "density", "seed", "budget", "method", "left", "right")

    def key(values):
        return tuple(str(values[k]) for k in order if k in values)

    for name in names:
        with (folder / (name + ".csv")).open(newline="") as handle:
            data = list(csv.DictReader(handle))
        tables[name] = {key(r): r for r in data}
        require(len(tables[name]) == len(data), "Duplicate row")

    def match(name, row):
        target = tables[name].pop(key(row))
        require(set(row) == set(target), "Table schema")
        for field, value in row.items():
            if isinstance(value, float):
                require(
                    math.isclose(float(target[field]), value, abs_tol=1e-12, rel_tol=1e-12), field
                )
            else:
                require(str(value) == target[field], field)

    for fixture in ("v1", "v2"):
        groups = defaultdict(list)
        for row in draws_for(ledger, fixture):
            match("fits", row)
            groups[row["density"]].append(row)
        for name, row in summaries(fixture, groups):
            match(name, row)
        print(fixture, "50 paired futures, scores to ranks and resampling verified", flush=True)
    require(not any(tables.values()), "Extra results")
    print("Verified 600 score vectors, 3,000 rankings and both review budgets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    verify(parser.parse_args().folder)
