"""Exhaustive offline Linkage ranking, with the browser's three work limits."""

import json
import math
from collections import defaultdict
from itertools import pairwise

from inference import sha

MAX_JOINS = 50_000
MAX_PATHS = 20_000
MAX_WORK = 4_000_000


class CapacityError(Exception):
    """No truncated or sampled inventories are ranked."""


def passive(events):
    """Project only observations used in local candidate construction."""
    return {
        i: dict(
            time=e["time"],
            source=e["source"],
            destination=e["destination"],
            auth=e["auth"].strip().lower(),
            logon=e["logon"].strip().lower(),
            success=e["success"],
        )
        for i, e in events.items()
    }


def mean(values):
    return math.fsum(values) / len(values)


def rank(events, model, short=False):
    table = model["log1p"]
    fit = model["linkage"]

    def log(x):
        return table[x] if x < len(table) else math.log1p(x)

    ids = [i for i, e in events.items() if e["source"] != e["destination"]]
    times = {i: events[i]["time"] for i in ids}
    types = {i: (events[i]["auth"], events[i]["logon"]) for i in ids}
    incoming, outgoing = defaultdict(list), defaultdict(list)
    for i in ids:
        incoming[events[i]["destination"]].append(i)
        outgoing[events[i]["source"]].append(i)
    before, after = {}, {}
    joins = 0
    for i in ids:
        before[i] = [j for j in incoming[events[i]["source"]] if 0 < times[i] - times[j] <= 1800]
        after[i] = [
            j for j in outgoing[events[i]["destination"]] if 0 < times[j] - times[i] <= 1800
        ]
        joins += len(after[i])
        if joins > MAX_JOINS:
            raise CapacityError

    rows = []
    work = paths = 0

    def score(steps, hosts):
        nonlocal work, paths
        paths += 1
        first, last = steps[0], steps[-1]
        work += len(before[first]) + len(after[last])
        work += sum(len(after[i]) + len(before[j]) for i, j in pairwise(steps))
        if paths > MAX_PATHS or work > MAX_WORK:
            raise CapacityError
        if short and (len(steps) > 3 or not all(events[i]["success"] for i in steps)):
            return
        gaps, competition, matches = [], [], []
        for i, j in pairwise(steps):
            between = sum(times[k] < times[j] for k in after[i]) + sum(
                times[k] > times[i] for k in before[j]
            )
            gaps.append(log(times[j] - times[i]))
            competition.append(log(between))
            matches.append(types[i] == types[j])
        ends = [(k, first) for k in before[first] if events[k]["source"] not in hosts]
        ends.extend((last, k) for k in after[last] if events[k]["destination"] not in hosts)
        features = dict(
            log_gap=mean(gaps),
            log_relay_competition=mean(competition),
            log_extensions=log(len(ends)),
            same_types=mean(matches),
            log_type_extensions=log(sum(types[i] == types[j] for i, j in ends)),
        )
        contributions = {
            k: b["weight"] * ((features[k] - b["mean"]) / b["scale"])
            for k, b in fit["terms"].items()
        }
        margin = fit["intercept"] + math.fsum(contributions.values())
        body = [[times[i], events[i]["source"], events[i]["destination"], *types[i]] for i in steps]
        digest = sha(json.dumps(body, separators=(",", ":")).encode("ascii"))
        row = dict(
            steps=steps,
            seconds=times[last] - times[first],
            features=features,
            contributions=contributions,
            margin=margin,
        )
        rows.append(((-margin, digest, "/".join(map(str, steps))), row))

    def extend(steps, hosts):
        if len(steps) > 1:
            score(steps, hosts)
        if len(steps) == 5:
            return
        for j in after[steps[-1]]:
            nxt = events[j]["destination"]
            if nxt not in hosts:
                extend([*steps, j], [*hosts, nxt])

    for i in ids:
        extend([i], [events[i]["source"], events[i]["destination"]])
    rows.sort(key=lambda r: r[0])
    return [row for _, row in rows]


def queue(events, model, short=False, paths=20, reads=None):
    result = dict(
        status="complete",
        scope="short" if short else "all",
        method="linkage",
        intercept=model["linkage"]["intercept"],
        budget={"paths": paths} if reads is None else {"reads": reads},
        candidates=None,
        reads=0,
        items=[],
    )
    try:
        ranked = rank(passive(events), model, short)
    except CapacityError:
        result["status"] = "capacity_exceeded"
        return result
    result["candidates"] = len(ranked)
    for i, row in enumerate(ranked, 1):
        cost = result["reads"] + len(row["steps"])
        if cost > reads if reads is not None else i > paths:
            break
        result["reads"] = cost
        hits = sum(events[k]["alert"] for k in row["steps"])
        result["items"].append(dict(rank=i, alerts=hits, **row))
    return result
