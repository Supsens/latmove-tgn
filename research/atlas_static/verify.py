"""Check the portable static-control ledger and reconstruct the published tables."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
PINS = {
    "v1": "60a71ed526c4fafc9f4b1690375ee52301151a2643094a7e777e60fab77e6c08",
    "v2": "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825",
}
GENERATORS = {
    "v1": dict(seed=2026, benign_events=4000, benign_chain_fraction=0.25),
    "v2": dict(seed=2027, benign_events=6000, benign_chain_fraction=0.40),
}
ARMS = ("first_directed", "first_symmetric", "uniform_directed", "uniform_symmetric")
SEEDS = (42, 43, 44)
FAMILIES = ("DCOM", "PassTheHash", "SSH", "WMI")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest_pairs(pairs):
    return sha("".join(f"{a},{b}\n" for a, b in pairs).encode())


def csv_table(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def credential(e):
    return e["authentication_type"], e["logon_type"]


def endpoints(e):
    return e["source_host"], e["destination_host"]


def fixture_data(name, source, result):
    check(sha(source.encode()) == PINS[name], "Changed simulation")
    events = list(csv.DictReader(io.StringIO(source)))
    for i, event in enumerate(events):
        event["id"] = str(i)
        event["t"] = int(event["timestamp"])
        event["truth"] = int(event["is_malicious"])
    train = [e for e in events if e["t"] < 115200]
    validation = [e for e in events if 115200 <= e["t"] < 147600]
    test = [e for e in events if e["t"] >= 147600]
    hosts = sorted({h for e in train for h in endpoints(e)})
    check(all(e["technique"] not in FAMILIES for e in train + validation), "Family in fit")
    check({e["technique"] for e in test if e["truth"]} == set(FAMILIES), "Test families")
    bg = [e for e in events if not e["truth"]]
    b = Counter(e["scenario_id"] for e in bg)
    spec = GENERATORS[name]
    generated = [n for sid, n in b.items() if sid.startswith("benign-s")]
    check(
        len(bg) == spec["benign_events"]
        and len(generated) == int(len(bg) * spec["benign_chain_fraction"] / 3),
        "Background counts",
    )
    attack = [e for e in test if e["truth"]]
    train_pairs = {credential(e) for e in train}
    train_positive = {credential(e) for e in train if e["truth"]}
    result["generator"].append(
        dict(
            fixture=name,
            **spec,
            background_calls=len(generated),
            generated_rows=sum(generated),
            multi_event_rows=sum(n for n in b.values() if n > 1),
            train=len(train),
            validation=len(validation),
            test=len(test),
            train_hosts=len(hosts),
            test_attack_rows=len(attack),
            both_hosts_seen=sum(set(endpoints(e)) <= set(hosts) for e in attack),
            pair_seen=sum(credential(e) in train_pairs for e in attack),
            pair_seen_positive=sum(credential(e) in train_positive for e in attack),
            distinct_test_paths=len({e["path_id"] for e in attack}),
            failed_terminals=sum(e["success"] == "0" for e in attack),
        )
    )
    for family in FAMILIES:
        rows = [e for e in attack if e["technique"] == family]
        pairs = {credential(e) for e in rows}
        check(len(pairs) == 1, "Unexpected within-family credential variation")
        auth, logon = pairs.pop()
        same = [e for e in train if credential(e) == (auth, logon)]
        positives = [e for e in same if e["truth"]]
        result["exposure"].append(
            dict(
                fixture=name,
                family=family,
                authentication=auth,
                logon=logon,
                test_attack_rows=len(rows),
                training_background=len(same) - len(positives),
                training_attack=len(positives),
                training_attack_names="|".join(sorted({e["technique"] for e in positives})),
            )
        )
    return hosts, train, validation, test


def negatives(meta, hosts, train, digest):
    index = {h: i for i, h in enumerate(hosts, 1)}
    ordered = [tuple(index[h] for h in endpoints(e)) for e in train]
    observed = set(ordered)
    arm = meta["arm"]
    candidates = {
        u: [
            v
            for v in index.values()
            if u != v
            and (u, v) not in observed
            and (arm.endswith("_directed") or (v, u) not in observed)
        ]
        for u in index.values()
    }
    rng = random.Random(meta["seed"])
    pairs = []
    for src, _ in ordered:
        pool = candidates[src]
        j = rng.randrange(len(pool)) if arm.startswith("uniform_") else 0
        pairs.append((src, pool[j]))
    check(digest_pairs(pairs) == digest, "Negative pair sequence differs")
    counts = Counter(dst for _, dst in pairs)
    top, frequency = counts.most_common(1)[0]
    return dict(
        **meta,
        rows=len(pairs),
        pairs=len(set(pairs)),
        destinations=len(counts),
        most_common=hosts[top - 1],
        frequency=frequency,
        reverse_positive=sum((v, u) in observed for u, v in pairs),
        sha256=digest,
    )


def threshold(scores, rule, size):
    check(len(scores) == size and all(0 <= s <= 1 for s in scores), "Validation scores")
    target = size // 20
    cutoff = sorted(scores, reverse=True)[target - 1]
    strict = sum(s >= cutoff for s in scores) > target
    admitted = sum(s > cutoff or (s == cutoff and not strict) for s in scores)
    check(
        rule
        == dict(
            validation_event_count=size,
            configured_budget_per_million=50000,
            target_alert_count=target,
            achieved_alert_count=admitted,
            achieved_validation_alerts_per_million=admitted * 1_000_000.0 / size,
            threshold=cutoff,
            threshold_semantics="strict" if strict else "inclusive",
        ),
        "Validation decision differs",
    )
    return cutoff, strict, admitted


def decode(edges, scores):
    def order(path):
        value = sum(math.log(max(scores[i], 1e-12)) for i in path)
        return -math.exp(value / len(path)), path

    beam = [(i,) for i in edges]
    found = []
    for _ in range(4):
        next_level = []
        for path in beam:
            last = edges[path[-1]]
            visited = {h for i in path for h in endpoints(edges[i])}
            for j, edge in edges.items():
                u, v = endpoints(edge)
                if (
                    u == last["destination_host"]
                    and v not in visited
                    and 0 < edge["t"] - last["t"] <= 1800
                ):
                    next_level.append((*path, j))
        beam = sorted(next_level, key=order)[:20]
        found.extend(beam)
    shorter = {
        path[i : i + k]
        for path in found
        for k in range(2, len(path))
        for i in range(len(path) - k + 1)
    }
    return sorted(set(found) - shorter, key=order)


def evaluate(test, cell, cutoff, strict):
    values = {e["id"]: s for e, s in zip(test, cell["scores"], strict=True)}
    check(all(0 <= s <= 1 for s in values.values()), "Test score")
    alerts = {
        e["id"]: e
        for e in test
        if values[e["id"]] > cutoff or (values[e["id"]] == cutoff and not strict)
    }
    paths = decode(alerts, values)
    check([list(p) for p in paths] == cell["paths"], "Decoded paths differ")
    returned = {i for p in paths for i in p}
    truth = defaultdict(list)
    for e in test:
        if e["truth"]:
            truth[e["path_id"]].append(e)
    check(len(truth) == 30, "Unexpected reference count")
    delays, hits = [], []
    counts = Counter(
        events=len(test),
        positives=sum(e["truth"] for e in test),
        alerts=len(alerts),
        tp=sum(e["truth"] for e in alerts.values()),
        references=len(truth),
        predictions=len(paths),
        detected=0,
        touched=0,
        complete_alerts=0,
        exact=0,
    )
    for label, events in truth.items():
        ids = tuple(e["id"] for e in events)
        times = [e["t"] for e in events if e["id"] in alerts]
        if times:
            delays.append(min(times) - events[0]["t"])
        counts["detected"] += bool(times)
        counts["touched"] += bool(returned.intersection(ids))
        counts["complete_alerts"] += len(times) == len(events)
        counts["exact"] += ids in paths
        if ids in paths:
            hits.append(label)
    return counts, delays, hits


def aggregate(parts):
    counts = Counter()
    delays, hits = [], []
    for c, d, h in parts:
        counts.update(c)
        delays.extend(d)
        hits.extend(h)
    tp = counts["tp"]
    fp = counts["alerts"] - tp
    return dict(
        **counts,
        fp=fp,
        f1=2 * tp / (counts["alerts"] + counts["positives"]),
        fpr=fp / (counts["events"] - counts["positives"]),
        median_delay=median(delays) if delays else None,
        exact_ids="|".join(hits),
    )


def tables(ledger):
    result = defaultdict(list)
    for name in GENERATORS:
        data = ledger[name]
        hosts, train, validation, test = fixture_data(name, data["csv"], result)
        for arm in ARMS:
            pooled = []
            for seed in SEEDS:
                meta = dict(fixture=name, arm=arm, seed=seed)
                fit = data["fits"][arm][str(seed)]
                result["negatives"].append(negatives(meta, hosts, train, fit["negatives"]))
                cutoff, strict, n = threshold(fit["validation"], fit["rule"], len(validation))
                parts = []
                for family in FAMILIES:
                    rows = [e for e in test if not e["truth"] or e["technique"] == family]
                    stats = evaluate(rows, fit["families"][family], cutoff, strict)
                    parts.append(stats)
                    result["cells"].append(dict(**meta, family=family, **aggregate([stats])))
                result["seeds"].append(
                    dict(
                        **meta,
                        validation=len(validation),
                        admitted=n,
                        cutoff=cutoff,
                        strict=strict,
                        **aggregate(parts),
                    )
                )
                pooled.extend(parts)
            result["models"].append(dict(fixture=name, arm=arm, **aggregate(pooled)))
    return {name + ".csv": csv_table(rows) for name, rows in result.items()}


def check_directory(out):
    manifest = json.loads((out / "receipt.json").read_bytes())
    ledger = json.loads(gzip.decompress((out / "ledger.json.gz").read_bytes()))
    reports = tables(ledger)
    check(set(manifest["outputs"]) == {*reports, "ledger.json.gz"}, "Missing report")
    for name, digest in manifest["outputs"].items():
        raw = (out / name).read_bytes()
        check(sha(raw) == digest, name + " digest")
        if name in reports:
            check(raw == reports[name], name + " reconstruction")
    print("Verified two simulated inputs, 24 fits' sampling and cutoffs, and 96 test cells.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    check_directory(parser.parse_args().folder)
