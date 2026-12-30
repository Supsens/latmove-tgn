"""Independently check score-to-path conversion and derive report tables with Python only."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from itertools import pairwise, product
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
METHODS = {"tgn": "TGN", "gru": "GRU", "graphsage": "GraphSAGE", "xgboost": "XGBoost"}
FAMILIES = ("DCOM", "PassTheHash", "SSH", "WMI")
SEEDS = (42, 43, 44)


def check(value, reason):
    if not value:
        raise ValueError(reason)


def matches(rule, s):
    check(0 <= s <= 1, "Invalid score")
    return (
        s >= rule["threshold"]
        if rule["threshold_semantics"] == "inclusive"
        else s > rule["threshold"]
    )


def ratio(n, d):
    return n / d if d else None


def combined(stats):
    sums = Counter()
    delays, completions = [], []
    for counts, d, c in stats:
        sums.update(counts)
        delays.extend(d)
        completions.extend(c)
    x = dict(sums)
    tp, fp, fn, tn = (x[k] for k in ("tp", "fp", "fn", "tn"))
    return dict(
        **x,
        events=tp + fn + fp + tn,
        positive=tp + fn,
        alerts=tp + fp,
        f1=ratio(2 * tp, 2 * tp + fp + fn),
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        fpr=ratio(fp, fp + tn),
        delay=median(delays) if delays else None,
        meanDelay=mean(delays) if delays else None,
        completionDelay=median(completions) if completions else None,
        alertRecall=ratio(x["detected"], x["paths"]),
        pathRecall=ratio(x["touched"], x["paths"]),
        exactRecall=ratio(x["exact"], x["paths"]),
    )


def nodes(edges):
    check(2 <= len(edges) <= 5, "Invalid hop count")
    for a, b in pairwise(edges):
        check(a["to"] == b["from"] and a["time"] < b["time"], "Disconnected host chain")
    return [edges[0]["from"], *(e["to"] for e in edges)]


def analyse(source, cell):
    method, family, seed = (cell[k] for k in ("method", "family", "seed"))
    rule = cell["rule"]
    pairs = zip(source["split"][family], cell["scores"], strict=True)
    events = {key: dict(source["events"][key], score=s, alert=matches(rule, s)) for key, s in pairs}
    truth = defaultdict(list)
    for key, event in events.items():
        if event["truth"]:
            truth[event["pathId"]].append(key)
    check(len(truth) == 30, "Unexpected truth inventory")
    counts = dict(
        tp=0,
        fp=0,
        fn=0,
        tn=0,
        paths=30,
        predicted=len(cell["paths"]),
        detected=0,
        touched=0,
        adjacent=0,
        exact=0,
        covered=0,
        allAlerted=0,
        within300=0,
        anyAdjacentAlerts=0,
        alertedFirst=0,
        benignPredictions=0,
    )
    for e in events.values():
        key = ("tp" if e["truth"] else "fp") if e["alert"] else ("fn" if e["truth"] else "tn")
        counts[key] += 1
    paths = []
    ordered = set()
    covered = set()
    linked = set()
    for p in cell["paths"]:
        ids = tuple(p["events"])
        edges = [events[i] for i in ids]
        host_sequence = nodes(edges)
        check(
            len(set(host_sequence)) == len(host_sequence)
            and all(e["alert"] for e in edges)
            and all(b["time"] - a["time"] <= 1800 for a, b in pairwise(edges)),
            "Ineligible chain",
        )
        check(
            math.isclose(
                math.exp(mean(math.log(max(1e-12, e["score"])) for e in edges)), p["score"]
            ),
            "Chain score differs",
        )
        ordered.add(ids)
        covered.update(ids)
        linked.update(pairwise(ids))
        truth_ids = sorted({e["pathId"] for e in edges if e["truth"]})
        counts["benignPredictions"] += int(not truth_ids)
        paths.append(
            dict(
                id=p["id"],
                nodes=host_sequence,
                edges=edges,
                score=p["score"],
                truthIds=truth_ids,
                exact=any(tuple(truth[t]) == ids for t in truth_ids),
            )
        )
    delays, completions, references = [], [], []
    for label, ids in sorted(truth.items()):
        edges = [events[i] for i in ids]
        check(
            [e["step"] for e in edges] == list(range(1, len(ids) + 1)), "Truth path order differs"
        )
        start = edges[0]["time"]
        alert_times = [e["time"] for e in edges if e["alert"]]
        delay = min(alert_times) - start if alert_times else None
        overlap = len(covered.intersection(ids))
        completed = [p["edges"][-1]["time"] - start for p in paths if label in p["truthIds"]]
        contiguous = any(p in linked for p in pairwise(ids))
        exact = tuple(ids) in ordered
        if delay is not None:
            delays.append(delay)
        if completed:
            completions.append(min(completed))
        counts["touched"] += int(overlap > 0)
        counts["covered"] += overlap
        counts["adjacent"] += int(contiguous)
        counts["detected"] += int(delay is not None)
        counts["within300"] += int(delay is not None and delay <= 300)
        counts["exact"] += int(exact)
        counts["allAlerted"] += int(len(alert_times) == len(ids))
        counts["anyAdjacentAlerts"] += int(
            any(a["alert"] and b["alert"] for a, b in pairwise(edges))
        )
        counts["alertedFirst"] += int(edges[0]["alert"])
        references.append(
            dict(
                id=label,
                nodes=nodes(edges),
                edges=edges,
                alertDelay=delay,
                touched=bool(overlap),
                exact=exact,
                adjacent=contiguous,
                covered=overlap,
                completionDelay=min(completed) if completed else None,
            )
        )
    check(
        counts["exact"] <= counts["adjacent"] <= counts["touched"] <= counts["detected"] <= 30
        and counts["exact"] <= counts["allAlerted"],
        "Impossible stage counts",
    )
    stats = (counts, delays, completions)
    result = dict(
        family=family,
        method=method,
        seed=seed,
        threshold=rule["threshold"],
        semantics=rule["threshold_semantics"],
        metrics=combined([stats]),
        paths=paths,
        references=references,
    )
    return result, stats


def output_table(out, name, rows):
    with (out / name).open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def generate(directory, out):
    out.mkdir(exist_ok=True, parents=True)
    fixtures = []
    results = defaultdict(list)
    references = []
    conditions = []
    for version in ("v2", "v1"):
        source = json.loads(gzip.decompress((directory / f"{version}.json.gz").read_bytes()))
        ds = source["manifest"]
        cells = []
        for raw in source["cells"]:
            cell, stats = analyse(source, raw)
            cells.append(cell)
            family, method, seed = cell["family"], cell["method"], cell["seed"]
            for fam, s in product((family, None), (seed, None)):
                results[version, method, fam, s].append(stats)
            meta = dict(fixture=version, family=family, method=method, seed=seed)
            conditions.append(dict(**meta, **raw["rule"], **cell["metrics"]))
            for ref in cell["references"]:
                references.append(
                    dict(
                        **meta,
                        id=ref["id"],
                        length=len(ref["edges"]),
                        alerts=sum(e["alert"] for e in ref["edges"]),
                        **{
                            k: ref[k]
                            for k in (
                                "touched",
                                "adjacent",
                                "exact",
                                "covered",
                                "alertDelay",
                                "completionDelay",
                            )
                        },
                    )
                )
        check(
            len(cells) == 48 and len({(c["method"], c["family"], c["seed"]) for c in cells}) == 48,
            "Missing or repeated condition",
        )
        summary = [
            dict(method=m, family=f, seed=s, metrics=combined(rows))
            for (v, m, f, s), rows in results.items()
            if v == version
        ]
        fixtures.append(
            dict(
                id=version,
                known=ds["known_techniques"],
                trainEnd=ds["train_end"],
                validationEnd=ds["validation_end"],
                cells=cells,
                summary=summary,
            )
        )
    atlas = dict(
        methods=[dict(id=m, label=label) for m, label in METHODS.items()],
        families=FAMILIES,
        seeds=SEEDS,
        fixtures=fixtures,
    )
    (out / "families.json").write_text(
        json.dumps(atlas, allow_nan=False, separators=(",", ":")) + "\n",
        encoding="utf8",
        newline="\n",
    )
    output_table(out, "cells.csv", conditions)
    output_table(out, "references.csv", references)
    for name, level in (("models", "model"), ("families", "family"), ("seeds", "seed")):
        rows = [
            dict(fixture=v, method=m, family=f, seed=s, **combined(group))
            for (v, m, f, s), group in results.items()
            if (f is None) == (level != "family") and (s is None) == (level != "seed")
        ]
        output_table(out, name + ".csv", rows)
    names = (
        "v1.json.gz",
        "v2.json.gz",
        "families.json",
        "models.csv",
        "families.csv",
        "cells.csv",
        "references.csv",
        "seeds.csv",
    )
    sha = {
        n: hashlib.sha256(((directory if n.endswith(".gz") else out) / n).read_bytes()).hexdigest()
        for n in names
    }
    (out / "checksums.json").write_text(
        json.dumps(sha, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print((out / "models.csv").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE / "results")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    generate(args.directory, args.out or args.directory)
