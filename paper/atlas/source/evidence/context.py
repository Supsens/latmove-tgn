"""Offline linkage sensitivity. Rank maximal context paths under equal review budgets."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

from report import HERE, check, matches, nodes, output_table

ROOT = HERE.parents[1]
K = 5


def identities(data):
    folder = "authchain" if data["id"] == "v1" else "authchain-v2"
    source = ROOT / "data/scenarios" / folder / "authchain.csv"
    check(
        hashlib.sha256(source.read_bytes()).hexdigest() == data["manifest"]["sha256"],
        "Fixture changed",
    )
    by_id = {}
    aliases = {}
    with source.open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            user = row["source_user"].strip().casefold()
            check(bool(user), "Unknown principal")
            if user not in aliases:
                aliases[user] = f"P{len(aliases) + 1:03d}"
            by_id[row["event_id"]] = aliases[user]
    return {i: by_id[e["id"]] for i, e in data["events"].items()}


def candidates(events, equal):
    """Use only source, destination, time and optionally principal equality."""
    leaving = defaultdict(list)
    for i, e in events.items():
        leaving[e["from"]].append(i)
    found = set()

    def visit(ids, hosts):
        if len(ids) >= 2:
            found.add(ids)
        if len(ids) == 5:
            return
        prev = events[ids[-1]]
        for j in leaving[prev["to"]]:
            nxt = events[j]
            if not 0 < nxt["time"] - prev["time"] <= 1800 or nxt["to"] in hosts:
                continue
            if equal and prev["principal"] != nxt["principal"]:
                continue
            visit((*ids, j), hosts | {nxt["to"]})

    for i, e in events.items():
        visit((i,), {e["from"], e["to"]})
    # Every proper contiguous subpath is contained in a one-edge extension.
    remove = {q for ids in found if len(ids) > 2 for q in (ids[:-1], ids[1:])}
    return found, found - remove


def path_score(path, events):
    return math.exp(math.fsum(math.log(max(events[i]["score"], 1e-12)) for i in path) / len(path))


def token(path, events):
    raw = "|".join(events[i]["id"] for i in path)
    return hashlib.sha256(raw.encode()).hexdigest()


def order(paths, events, policy):
    def key(path):
        if policy == "shortest":
            priority = (events[path[-1]]["time"] - events[path[0]]["time"]) / len(path[1:])
        elif policy == "peak":
            priority = -max(events[i]["score"] for i in path)
        else:
            priority = -path_score(path, events)
        return priority, token(path, events)

    return sorted(paths, key=key)


def metrics(inventory, ranked, truth):
    selected = ranked[:K]
    actual = set(truth.values())
    check(len(selected) == len(set(selected)) == K and len(actual) == 30, "Incomplete review set")
    union = {i for ids in selected for i in ids}
    pairs = {p for ids in selected for p in pairwise(ids)}
    return dict(
        refs=len(actual),
        proposals=len(inventory),
        generated=len(actual & inventory),
        candidates=len(ranked),
        retained=len(actual.intersection(ranked)),
        reviews=len(selected),
        edgeReviews=sum(map(len, selected)),
        touched=sum(bool(union.intersection(t)) for t in actual),
        linked=sum(any(p in pairs for p in pairwise(t)) for t in actual),
        exact=len(actual.intersection(selected)),
        randomExpected=K * len(actual.intersection(ranked)) / len(ranked),
    )


def browser_cell(meta, ranked, truth, events, policy):
    paths = []
    top = ranked[:K]
    union = {i for path in top for i in path}
    for rank, ids in enumerate(top, 1):
        edges = [events[i] for i in ids]
        value = path_score(ids, events)
        if policy == "peak":
            value = max(e["score"] for e in edges)
        if policy == "shortest":
            value = (edges[-1]["time"] - edges[0]["time"]) / (len(edges) - 1)
        paths.append(
            dict(
                id="ctx-" + token(ids, events)[:16],
                nodes=nodes(edges),
                rank=rank,
                edges=edges,
                score=value,
                truthIds=sorted({e["pathId"] for e in edges if e["truth"]}),
                exact=ids in truth.values(),
            )
        )
    ranks = {p: i for i, p in enumerate(ranked, 1)}
    refs = [
        dict(id=label, rank=ranks.get(ids), touched=bool(union.intersection(ids)), exact=ids in top)
        for label, ids in sorted(truth.items())
    ]
    return dict(**meta, paths=paths, references=refs, candidates=len(ranked))


def generate(directory, out, portable=False):
    out.mkdir(exist_ok=True, parents=True)
    details, examples, diagnostics = [], [], []
    totals = defaultdict(Counter)
    principals = {}
    for version in ("v2", "v1"):
        data = json.loads(gzip.decompress((directory / f"{version}.json.gz").read_bytes()))
        aliases = (
            json.loads((directory / "principals.json").read_bytes())[version]
            if portable
            else identities(data)
        )
        principals[version] = aliases
        for family, ids in data["split"].items():
            passive = {
                i: {
                    **{k: data["events"][i][k] for k in ("from", "to", "time")},
                    "principal": aliases[i],
                }
                for i in ids
            }
            inventories = {
                name: candidates(passive, name == "principal") for name in ("host", "principal")
            }
            grouped = defaultdict(list)
            for i in ids:
                e = data["events"][i]
                if e["truth"]:
                    grouped[e["pathId"]].append(i)
            truth = {label: tuple(keys) for label, keys in grouped.items()}
            users = [
                {aliases[i] for i in ids if data["events"][i]["truth"] == flag}
                for flag in (False, True)
            ]
            diagnostics.append(
                dict(
                    fixture=version,
                    family=family,
                    benignPrincipals=len(users[0]),
                    positivePrincipals=len(users[1]),
                    sharedPrincipals=len(users[0] & users[1]),
                    samePrincipalTruth=sum(
                        len({aliases[i] for i in path}) == 1 for path in truth.values()
                    ),
                )
            )
            for cell in data["cells"]:
                if cell["family"] != family:
                    continue
                meta = dict(
                    fixture=version, family=family, seed=cell["seed"], method=cell["method"]
                )
                events = {
                    i: dict(
                        data["events"][i],
                        score=s,
                        alert=matches(cell["rule"], s),
                        principal=aliases[i],
                    )
                    for i, s in zip(ids, cell["scores"], strict=True)
                }
                for group, (all_paths, maximal) in inventories.items():
                    policies = ["geometric"]
                    if cell["method"] == "tgn":
                        policies += ["peak", "shortest"]
                    for policy in policies:
                        ranked = order(maximal, events, policy)
                        arm = cell["method"] if policy == "geometric" else policy
                        counts = metrics(all_paths, ranked, truth)
                        details.append(dict(**meta, policy=policy, group=group, **counts))
                        totals[version, group, arm].update(counts)
                        if group == "principal":
                            view = browser_cell(meta, ranked, truth, events, policy)
                            if policy == "geometric":
                                examples.append(view)
                            else:
                                examples[-1][policy] = view["paths"]
    summary = [dict(fixture=v, group=g, method=a, **counts) for (v, g, a), counts in totals.items()]
    output_table(out, "context_models.csv", summary)
    output_table(out, "context_cells.csv", details)
    output_table(out, "identity_diagnostic.csv", diagnostics)
    text = json.dumps(dict(cells=examples, summary=summary), allow_nan=False, separators=(",", ":"))
    (out / "context.json").write_text(text + "\n", encoding="utf8", newline="\n")
    (out / "principals.json").write_text(
        json.dumps(principals, separators=(",", ":")) + "\n", encoding="utf8", newline="\n"
    )
    print((out / "context_models.csv").read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE / "results")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--portable", action="store_true")
    args = parser.parse_args()
    generate(args.directory, args.out or args.directory, args.portable)
