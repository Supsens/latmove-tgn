"""Offline, label-blind construction and ranking of complete candidate paths."""

import hashlib
import json
import math
from collections import defaultdict
from itertools import pairwise
from typing import NamedTuple

FEATURES = (
    "log_gap",
    "log_relay_competition",
    "log_extensions",
    "same_types",
    "log_type_extensions",
    "same_account",
    "log_account_extensions",
    "peak_risk",
    "mean_log_risk",
)
VARIANTS = {
    "structural": FEATURES[:3],
    "linkage": FEATURES[:5],
    "linkage_tgn": FEATURES[:5] + FEATURES[-2:],
    "account": FEATURES[:7],
    "account_tgn": FEATURES,
}
CONTROLS = ("gap", "peak", "geometric", "types_gap", "account_gap", "closed_types_gap")


class Observation(NamedTuple):
    time: int
    src: str
    dst: str
    auth: str
    logon: str
    account: str


def same_types(a, b):
    return (a.auth, a.logon) == (b.auth, b.logon)


def same_account(a, b):
    return bool(a.account) and a.account == b.account


def digest(value):
    body = json.dumps(value, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(body).hexdigest()


def average(values):
    return math.fsum(values) / len(values)


class Inventory:
    """Identifiers are only join keys. The tie hash uses five passive fields per event."""

    def __init__(self, observations):
        self.obs = observations
        incoming, outgoing = defaultdict(list), defaultdict(list)
        for i, e in observations.items():
            if e.src == e.dst:
                raise ValueError("These fixtures contain no self-loops")
            incoming[e.dst].append(i)
            outgoing[e.src].append(i)
        self.before, self.after = {}, {}
        for i, e in observations.items():
            self.before[i] = [
                j for j in incoming[e.src] if 0 < e.time - observations[j].time <= 1800
            ]
            self.after[i] = [
                j for j in outgoing[e.dst] if 0 < observations[j].time - e.time <= 1800
            ]
        self.ties = {}
        self.base = {}
        self.gap = {}
        for i, e in observations.items():
            self.extend((i,), {e.src, e.dst})
        if len(set(self.ties.values())) != len(self.ties):
            raise ValueError("Non-unique passive observation sequence")
        self.paths = sorted(self.base, key=self.ties.get)

    def extend(self, path, nodes):
        if len(path) > 1:
            self.describe(path, nodes)
        if len(path) < 5:
            for j in self.after[path[-1]]:
                v = self.obs[j].dst
                if v not in nodes:
                    self.extend((*path, j), nodes | {v})

    def describe(self, path, nodes):
        q = self.obs
        events = [q[i] for i in path]
        self.ties[path] = digest([e[:5] for e in events])
        self.gap[path] = (events[-1].time - events[0].time) / (len(path) - 1)
        gaps, competition, types, accounts = [], [], [], []
        for i, j in pairwise(path):
            a, b = q[i], q[j]
            gaps.append(math.log1p(b.time - a.time))
            # The two sets are disjoint because there are no self-loops.
            others = sum(q[k].time < b.time for k in self.after[i])
            others += sum(q[k].time > a.time for k in self.before[j])
            competition.append(math.log1p(others))
            types.append(same_types(a, b))
            accounts.append(same_account(a, b))
        ends = [(q[k], events[0]) for k in self.before[path[0]] if q[k].src not in nodes] + [
            (events[-1], q[k]) for k in self.after[path[-1]] if q[k].dst not in nodes
        ]
        self.base[path] = (
            average(gaps),
            average(competition),
            math.log1p(len(ends)),
            average(types),
            math.log1p(sum(same_types(a, b) for a, b in ends)),
            average(accounts),
            math.log1p(sum(same_account(a, b) for a, b in ends)),
        )

    def matrix(self, scores):
        result = {}
        for p in self.paths:
            risks = [scores[i] for i in p]
            log_risk = average([math.log(max(1e-12, s)) for s in risks])
            values = (*self.base[p], max(risks), log_risk)
            result[p] = dict(zip(FEATURES, values, strict=True))
        return result

    def rank(self, features, models):
        """Order by descending margin or rule priority, then ascending passive digest."""
        keys = {}
        for p, x in features.items():
            same = x["same_types"] == 1
            closed = same and x["log_type_extensions"] == 0
            keys[p] = dict(
                gap=self.gap[p],
                peak=-x["peak_risk"],
                geometric=-x["mean_log_risk"],
                types_gap=(not same, self.gap[p]),
                account_gap=(x["same_account"] < 1, self.gap[p]),
                closed_types_gap=(not closed, not same, self.gap[p]),
                **{k: -margin(model, x) for k, model in models.items()},
            )
        # self.paths is already in tie order.
        return {
            k: sorted(self.paths, key=lambda p, name=k: keys[p][name])
            for k in (*CONTROLS, *VARIANTS)
        }


def contributions(model, x):
    return {
        k: term["weight"] * ((x[k] - term["mean"]) / term["scale"])
        for k, term in model["terms"].items()
    }


def margin(model, x):
    return model["intercept"] + math.fsum(contributions(model, x).values())
