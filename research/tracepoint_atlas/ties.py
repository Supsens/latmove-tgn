"""Sensitivity to an arbitrary ordering of tied scores at one review per route."""

from collections import Counter, defaultdict
from functools import cache
from itertools import groupby

from evidence import check, route


def random_mean(routes, k):
    """Expected hits for a uniform permutation of tied candidate occurrences.

    A route with m tied candidates has m chances to be selected first. After it
    wins, its remaining candidates can be discarded. Within equal multiplicity
    classes, the selected routes are a simple random sample. Memoizing class
    counts therefore suffices to compute the expectation without simulation.
    """
    frequencies = Counter(n for n, _ in routes)
    sizes = tuple(sorted(frequencies))
    rewards = tuple(
        sum(g for n, g in routes if n == size) / (size * frequencies[size]) for size in sizes
    )
    if k == len(routes):
        return sum(g / n for n, g in routes)

    @cache
    def expected(counts, slots):
        if slots == 0:
            return 0.0
        total = sum(n * m for n, m in zip(sizes, counts, strict=True))
        result = 0.0
        for j, m in enumerate(counts):
            if m:
                reduced = (*counts[:j], m - 1, *counts[j + 1 :])
                result += (sizes[j] * m / total) * (rewards[j] + expected(reduced, slots - 1))
        return result

    return expected(tuple(frequencies[n] for n in sizes), k)


def limits(rows, ranked, scores, truth, k=5):
    """Exact extrema and mean for ties, without moving any unequal scores."""
    seen = set()
    low = high = hits = 0
    mean = 0.0
    for _, ids in groupby(ranked, key=scores.__getitem__):
        by_route = defaultdict(list)
        for i in ids:
            key = route(rows[i])
            if key not in seen:
                by_route[key].append(i in truth)
        if not by_route:
            continue
        slots = min(k - len(seen), len(by_route))
        routes = [(len(xs), sum(xs)) for xs in by_route.values()]
        hits += sum(xs[0] for xs in list(by_route.values())[:slots])
        low += max(0, slots - sum(g < n for n, g in routes))
        high += min(slots, sum(g > 0 for _, g in routes))
        mean += random_mean(routes, slots)
        seen.update(by_route)
        if len(seen) >= k:
            break
    check(low <= hits <= high and low - 1e-8 <= mean <= high + 1e-8, "Inconsistent tie bounds")
    return dict(
        blocks=1, hits=hits, minimum=low, mean=mean, maximum=high, variable_blocks=int(low != high)
    )


def summarize(data):
    return [
        dict(capture=name, arm=arm, cap=1, k=5, **{**metrics, "mean": round(metrics["mean"], 8)})
        for (name, arm), metrics in data.items()
    ]
