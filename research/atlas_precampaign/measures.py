"""Computations on the public rank ledger. No third-party packages required."""

from __future__ import annotations

from collections import Counter
from math import fsum

NAMES = ("marginal", "recent", "static", "graph-42", "graph-43", "graph-44")
BUDGETS = (100, 1000, 10000, 100000)
EXPOSURE = ("seen", "newSourceOnly", "newDestinationOnly", "bothNew")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def ratio(num, den):
    return num / den if den else None


def decisions(n, p, alerts, hits):
    check(
        0 <= hits <= min(p, alerts) and alerts - hits <= n - p and max(p, alerts) <= n, "Decisions"
    )
    return dict(
        n=n,
        tags=p,
        alerts=alerts,
        hits=hits,
        unmatched=alerts - hits,
        precision=ratio(hits, alerts),
        recall=ratio(hits, p),
        f1=ratio(2 * hits, p + alerts),
        fpr=ratio(alerts - hits, n - p),
    )


def rank_metrics(n, bands, budgets=BUDGETS):
    """One (strictly above, tied, tagged in tie) triple per tagged level, highest first."""
    p = sum(r[2] for r in bands)
    check(n >= p > 0, "Empty reference")
    before = 0
    end = 0
    au = 0
    terms = []
    bounds = {str(b): [0, 0] for b in budgets}
    for a, t, k in bands:
        check(end <= a and 0 < k <= t and a + t <= n, "Invalid rank band")
        terms.append(k * (before + k) / (a + t))
        au += k * (2 * ((n - p) - (a - before)) - (t - k))
        for budget in budgets:
            take = min(t, max(budget - a, 0))
            bounds[str(budget)][0] += max(0, take - (t - k))
            bounds[str(budget)][1] += min(take, k)
        before += k
        end = a + t
    return dict(
        ap=fsum(terms) / p,
        auroc=ratio(au, 2 * p * (n - p)),
        at=bounds,
        firstRank=[bands[0][0] + 1, bands[0][0] + bands[0][1] - bands[0][2] + 1],
    )


def metrics(book, name, horizon, override=None):
    index = book["names"].index(name)
    days = [d for d in book["daily"] if d["meta"]["period"]["day"] < horizon]
    n = sum(d["meta"]["remote"] for d in days)
    positives = [r for r in book["references"] if r["day"] < horizon]
    if override is not None:
        check(override["day"] < horizon, "Ambiguity window")
        positives = sorted([*positives, override], key=lambda r: r["id"])
    levels = book["levels"][name]
    models = [d["models"][name] for d in days]
    count = Counter(r["scores"][index] for r in positives)
    bands = [
        (sum(rec["above"][j] for rec in models), sum(rec["equal"][j] for rec in models), count[z])
        for j, z in enumerate(levels)
        if z in count
    ]
    check(sum(r[2] for r in bands) == len(positives), "Missing level")
    policy = book["policies"][name]

    def flagged(r):
        score = r["scores"][index]
        return score > policy["score"] or (policy["inclusive"] and score == policy["score"])

    ranks = rank_metrics(n, bands)
    hits = [r for r in positives if flagged(r)]
    alerts = sum(sum(m["alerts"]) for m in models)
    first = positives[0]["tick"]
    delay = hits[0]["tick"] - first if hits else None

    def cold(r):
        return r["newSource"] + 2 * r["newDestination"]

    exposure = {
        k: decisions(
            sum(d["exposure"][j] for d in days),
            sum(cold(r) == j for r in positives),
            sum(m["alerts"][j] for m in models),
            sum(cold(r) == j for r in hits),
        )
        for j, k in enumerate(EXPOSURE)
    }
    return dict(
        **ranks,
        **decisions(n, len(positives), alerts, len(hits)),
        prevalence=len(positives) / n,
        sources=len({r["src"] for r in positives}),
        sourcesHit=len({r["src"] for r in hits}),
        delay=delay,
        exposure=exposure,
        unknown=sum(d["meta"]["unknown"] for d in days),
        tagsUnknown=sum(r["unknown"] for r in positives),
        thresholdTies=sum(m["boundary"] for m in models),
    )


def summarize(book):
    end = 1 + book["daily"][-1]["meta"]["period"]["day"]
    full = {name: metrics(book, name, end) for name in NAMES}
    early = {name: metrics(book, name, 30) for name in NAMES}
    change = {
        name: dict(
            n=full[name]["n"] - early[name]["n"],
            alerts=full[name]["alerts"] - early[name]["alerts"],
            deltaAP=full[name]["ap"] - early[name]["ap"],
        )
        for name in NAMES
    }
    delta = [full[g]["ap"] - full["recent"]["ap"] for g in NAMES[3:]]
    sensitivity = {
        str(row["id"]): {name: metrics(book, name, end, row) for name in NAMES}
        for row in book["ambiguous"]
    }
    return dict(
        full=full,
        through30=early,
        tail=change,
        ambiguity=sensitivity,
        delta=delta,
        meanDelta=fsum(delta) / len(delta),
        policies=book["policies"],
        calibration=book["calibration"]["remote"],
    )
