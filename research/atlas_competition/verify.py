"""Calculate conditional expected AP from compact tie counts, no scientific packages."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from functools import lru_cache
from pathlib import Path

HOME = Path(__file__).resolve().parent
SOURCE = HOME.parent / "atlas_continuous" / "results"
DESIGN = "96500cc983e5ca5b2b83a02ce56fd970b720aba2256d84ffaa413388eacf2dd5"
SIZES = (1000, 10000, 100000, 250000, 1000000, 5000000, 10000000, 25000000)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@lru_cache(maxsize=20000)
def expectation(n, u, m, h):
    """Hypergeometric rank probabilities by ratios from the integer mode.

    Stop when the sum of all unexpanded terms is below 2e-19 times the
    modal mass (ignoring floating point roundoff). Neither precision term
    exceeds one. The bound concerns truncation only.
    """
    check(1 <= m <= n and 0 <= u <= n and h > 0, "Invalid sampling arguments")
    lower, upper = max(0, m + u - n), min(m, u)
    mode = min(upper, (m + 1) * (u + 1) // (n + 2))
    check(lower <= mode <= upper, "Mode outside support")
    weights = [1.0]
    index = [mode]
    tail = 0.0
    for direction in (-1, 1):
        k = mode
        w = 1.0
        limit = lower if direction == -1 else upper
        while k != limit:
            if direction == -1:
                ratio = (k * (n - u - m + k)) / ((u - k + 1) * (m - k + 1))
            else:
                ratio = ((u - k) * (m - k)) / ((k + 1) * (n - u - m + k + 1))
            check(0 < ratio <= 1, "Expected an outward nonincreasing mass")
            w *= ratio
            if ratio < 1 and w < 1e-19 * (1 - ratio):
                tail += w / (1 - ratio)
                break
            k += direction
            index.append(k)
            weights.append(w)
    z = math.fsum(weights)
    mean = math.fsum(w * k for k, w in zip(index, weights, strict=True)) / z
    check(math.isclose(mean, m * u / n, abs_tol=2e-11, rel_tol=5e-13), "Mean rank")
    check(tail / z <= 2e-19, "Tail truncation")
    raw = math.fsum(w * (h / (h + k)) for k, w in zip(index, weights, strict=True)) / z
    scaled = (
        math.fsum(w * ((m * h) / (m * h + n * k)) for k, w in zip(index, weights, strict=True)) / z
    )
    check(h / (h + u) - 2e-14 <= scaled <= raw + 2e-14 <= 1 + 4e-14, "Jensen bounds")
    return raw, scaled


def aggregate(population, eligible, draws):
    pairs = [expectation(eligible, u, draws, h) for h, u in population]
    return tuple(math.fsum(p[k] for p in pairs) / len(population) for k in (0, 1))


def counts(days, scores):
    h = [sum(y >= x for y in scores) for x in scores]
    u = [sum(d["above"][i] + d["equal"][i] for d in days) - h[i] for i in range(len(h))]
    return list(zip(h, u, strict=True)), sum(d["rows"] for d in days) - len(scores)


def observed(sample, ratio):
    return math.fsum(h / (h + ratio * u) for h, u in sample) / len(sample)


def table(ledger):
    result, points = [], []
    for name, run in sorted(ledger["models"].items()):
        s, c = run["tag_scores"], run["cohorts"]
        days = c.get("unambiguous", c["census"])
        group, n = counts(days, s)
        sample, m = counts(c["sample"], s)
        check(len(group) == len(sample) == 50 and m == 250000, "Test population")
        check(n in (66599543, 66599541), "Unmatched population")
        for i, ((h, u), (j, k)) in enumerate(zip(group, sample, strict=True)):
            check(h == j and k <= u and m - k <= n - u, "Not a subset")
            points.append(dict(model=name, case=i + 1, H=h, U=u, K=k, N=n))
        true = observed(group, 1)
        last = 1.0
        for size in (*SIZES, n):
            raw, scaled = aggregate(group, n, size)
            check(last + 1e-13 >= raw, "Adding competitors improved expected AP")
            last = raw
            if size == n:
                check(abs(raw - true) + abs(scaled - true) < 1e-13, "Census limit")
            result.append(
                dict(
                    model=name,
                    draws=size,
                    eligible=n,
                    expected=raw,
                    expanded=scaled,
                    exact=true,
                    sampled=observed(sample, 1) if size == m else "",
                    adjusted=observed(sample, n / m) if size == m else "",
                )
            )
    check(len(result) == 135 and len(points) == 750, "Incomplete models")
    return result, points


def dump(rows):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: f"{v:.13g}" if isinstance(v, float) else v for k, v in row.items()})
    return f.getvalue().encode()


def run(source, out, write):
    check(sha(HOME / "DESIGN.md") == DESIGN, "Changed analysis design")
    name = "rank_ledger.json.gz"
    digest = sha(source / name)
    check(digest == json.loads((source / "digests.json").read_bytes())[name], "Changed ranks")
    rows, counts_by_tag = table(json.loads(gzip.decompress((source / name).read_bytes())))
    payload = {"expected.csv": dump(rows), "counts.csv": dump(counts_by_tag)}
    record = {
        "design": DESIGN,
        "ledger": digest,
        "source": sha(Path(__file__)),
        "outputs": {k: hashlib.sha256(raw).hexdigest() for k, raw in payload.items()},
    }
    payload["receipt.json"] = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
    if write:
        out.mkdir(parents=True, exist_ok=False)
    for key, data in payload.items():
        if write:
            (out / key).write_bytes(data)
        check((out / key).read_bytes() == data, "Non-reproducible output " + key)
    print("Checked 750 fixed-score tag ranks and 135 expected AP calculations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=HOME / "results")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    run(args.input, args.out, args.write)
