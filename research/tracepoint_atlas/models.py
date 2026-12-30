"""Train two retrospective controls. Rankings have no access to evaluation receipts."""

from bisect import bisect_left, bisect_right
from collections import Counter

import numpy as np
from evidence import check, pair, route
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from scripts import observed_path_fit as fit

ARMS = {
    "fitted": "Pair logistic",
    "local": "Local logistic",
    "timing": "Timing lookup",
    "native": "Native continuity",
    "gap": "Shortest gap",
}
CAPS = (1, 0)  # 0 permits repeats
BUDGETS = tuple(range(1, 11))


def bins(events, rows):
    """Count intervening successes in the whole block, regardless of endpoint."""
    ticks = {e["event_id"]: e["timestamp_ns"] for e in events}
    successes = sorted(ticks[e["event_id"]] for e in events if e["outcome"] == "success")
    result = []
    for row in rows:
        a, b = pair(row)
        n = bisect_left(successes, ticks[b]) - bisect_right(successes, ticks[a])
        check(n >= 0, "Nonpositive elapsed time")
        result.append((int(row["account_equal"]), (n + 1).bit_length() - 1))
    return result


def train(blocks, published):
    check({b.capture for b in blocks} == {"capture", "capture-slow"}, "Development data only")
    matrices, labels = [], []
    counts, positives = Counter(), Counter()
    for b in blocks:
        matrix = fit.features(b.events, b.candidates)
        matrices.append(matrix)
        for row, key in zip(b.candidates, bins(b.events, b.candidates), strict=True):
            hit = pair(row) in b.truth
            counts[key] += 1
            positives[key] += hit
            labels.append(hit)
    x = np.vstack(matrices)
    check(len(x) == 22669 and sum(labels) == 768, "Unexpected training population")
    scaler = StandardScaler().fit(x)
    np.testing.assert_allclose(scaler.mean_, published["mean"], rtol=1e-11)
    np.testing.assert_allclose(scaler.scale_, published["scale"], rtol=1e-11)
    standardized = scaler.transform(x)

    def estimate(start):
        return LogisticRegression(
            C=1,
            class_weight="balanced",
            solver="lbfgs",
            max_iter=2000,
            tol=1e-9,
        ).fit(standardized[:, start:], labels)

    # The paired full refit must first recover the released seven-feature model.
    full = estimate(0)
    np.testing.assert_allclose(full.coef_[0], published["coefficients"], atol=1e-7, rtol=0)
    np.testing.assert_allclose(full.intercept_[0], published["intercept"], atol=1e-7, rtol=0)
    local = estimate(1)
    model = dict(
        format="tracepoint-local-logistic-v1",
        features=fit.FEATURES[1:],
        mean=scaler.mean_[1:].tolist(),
        scale=scaler.scale_[1:].tolist(),
        coefficients=local.coef_[0].tolist(),
        intercept=float(local.intercept_[0]),
    )
    lookup = [
        dict(
            equal=e,
            bin=g,
            positives=positives[e, g],
            total=counts[e, g],
            score=(positives[e, g] + 1) / (counts[e, g] + 2),
        )
        for e, g in sorted(counts)
    ]
    return model, lookup


def score(events, rows, published, local, lookup):
    matrix = fit.features(events, rows)
    coefficients = np.asarray(local["coefficients"])
    z = ((matrix[:, 1:] - local["mean"]) / local["scale"]) @ coefficients + local["intercept"]
    timing = {(r["equal"], r["bin"]): r["score"] for r in lookup}
    # Empty development cells back off to the overall smoothed development rate.
    base = (sum(r["positives"] for r in lookup) + 1) / (sum(r["total"] for r in lookup) + 2)
    return dict(
        native=[float(r["frozen_score"]) for r in rows],
        fitted=fit.probabilities(matrix, published).tolist(),
        local=np.exp(-np.logaddexp(0.0, -z)).tolist(),
        timing=[timing.get(key, base) for key in bins(events, rows)],
        gap=[int(r["gap_ns"]) for r in rows],
    )


def order(rows, scores, arm):
    direction = 1 if arm == "gap" else -1
    return sorted(range(len(rows)), key=lambda i: (direction * scores[i], rows[i]["candidate_id"]))


def restrict(rows, order_ids, cap):
    if cap == 0:
        return order_ids
    check(cap == 1, "Unsupported route allowance")
    seen, ids = set(), []
    for i in order_ids:
        hosts = route(rows[i])
        if hosts not in seen:
            seen.add(hosts)
            ids.append(i)
    return ids


def rank(events, rows, published, local, lookup, sealed):
    scores = score(events, rows, published, local, lookup)
    if "fitted_scores" in sealed:
        np.testing.assert_allclose(scores["fitted"], sealed["fitted_scores"], atol=1e-12, rtol=0)
        scores["fitted"] = sealed["fitted_scores"]
    queues = {}
    for arm in ARMS:
        by_score = order(rows, scores[arm], arm)
        for cap in CAPS:
            queue = restrict(rows, by_score, cap)
            if cap == 1 and arm in ("native", "fitted"):
                check(
                    [rows[i]["candidate_id"] for i in queue] == sealed[arm],
                    f"Sealed queue differs for {arm}",
                )
            if cap == 0 and arm == "fitted" and "repeats" in sealed:
                check(
                    [rows[i]["candidate_id"] for i in queue[:5]] == sealed["repeats"],
                    "Sealed repeat policy differs",
                )
            queues[arm, cap] = queue
    return scores, queues
