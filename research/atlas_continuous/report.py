"""Compress timestamp-aligned scores into daily tie, rank and cutoff proofs.

This pass reads the score files without fitting or revising any predictor. All scores
remain continuous across day boundaries. The daily boundaries allow deletion checks.
"""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
from pathlib import Path

import numpy as np
import polars as pl
from census import DAY, HERE, JOINT, V3, require, sampled, save, sha
from detectors import AMBIGUOUS, NAMES, REMOTE, SAMPLE, TAG
from sklearn.metrics import average_precision_score


def cutoff(scores, kind, fixed=None):
    cap = len(scores) // 1000
    require(cap > 0, "Insufficient validation data")
    value = fixed if fixed is not None else float(np.partition(scores, -cap)[-cap])
    greater = int(np.count_nonzero(scores > value))
    equal = int(np.count_nonzero(scores == value))
    inclusive = fixed is not None or greater + equal <= cap
    if fixed is None:
        require(greater < cap <= greater + equal, "Incorrect calibration rank")
    return dict(
        name=kind,
        n=len(scores),
        threshold=value,
        inclusive=inclusive,
        above=greater,
        equal=equal,
        capacity=cap if fixed is None else None,
    )


def threshold_summary(score, rule):
    return [
        int(np.count_nonzero(score > rule["threshold"])),
        int(np.count_nonzero(score == rule["threshold"])),
    ]


def rank_day(x, tag_scores, rules):
    # Independent of tie order. Save the numbers strictly above and at a tag.
    ordered = np.sort(x)
    ge = len(x) - np.searchsorted(ordered, tag_scores, side="left")
    gt = len(x) - np.searchsorted(ordered, tag_scores, side="right")
    return dict(
        rows=len(x),
        cut=[threshold_summary(x, r) for r in rules],
        above=gt.tolist(),
        equal=(ge - gt).tolist(),
    )


def masked(flags, cohort):
    if cohort == "sample":
        return (flags & SAMPLE) != 0
    if cohort == "remote":
        return (flags & REMOTE) != 0
    if cohort == "unambiguous":
        return (flags & AMBIGUOUS) == 0
    if cohort == "census":
        return slice(None)
    raise ValueError(cohort)


def ranking(model, v, test, vf, tf, days, cut, original=None, positives=50):
    """Produce a small additive rank ledger and cross-check the combined event counts."""
    tagged = (tf & TAG) != 0
    tags = test[tagged]
    require(len(tags) == positives, "Tag count")
    require(np.all(tagged == ((tf & (SAMPLE | TAG)) == (SAMPLE | TAG))), "Tag omitted from sample")
    require(np.all(tf[tagged] & REMOTE), "Tag missing in remote restriction")
    vm = (vf & SAMPLE) != 0
    if model in {"source", "current"}:
        controls = [cutoff(v, "binary", 0.5)]
    else:
        controls = [cutoff(v[vm], "sample"), cutoff(v, "census")]
        if cut is not None:
            # This threshold was determined by validation *with sampled histories*.
            controls.insert(0, dict(cut))
    for rule in controls:
        rule["restoredValidation"] = threshold_summary(v, rule)
        rule["restoredValidationTags"] = threshold_summary(v[vf & TAG != 0], rule)
    ledger = dict(tag_scores=tags.tolist(), rules=controls, cohorts={})
    cohorts = ["sample", "census", "remote"]
    if np.any(tf & AMBIGUOUS):
        cohorts.append("unambiguous")
    for name in cohorts:
        day_counts = []
        for d, sl in days.items():
            x = test[sl][masked(tf[sl], name)]
            ranks = rank_day(x, tags, controls)
            day_counts.append(dict(day=d, **ranks))
        ledger["cohorts"][name] = day_counts
        for j, rule in enumerate(controls):
            whole = test[masked(tf, name)] if name != "census" else test
            observed = threshold_summary(whole, rule)
            daily = [sum(z["cut"][j][k] for z in day_counts) for k in (0, 1)]
            require(observed == daily, "Day cutoff reduction")
            del whole
        if name == "sample":
            target = masked(tf, name)
            ap = average_precision_score(tagged[target], test[target])
            ge = np.sum([np.array(row["above"]) + row["equal"] for row in day_counts], axis=0)
            expected = np.mean([(tags >= t).sum() / n for t, n in zip(tags, ge, strict=True)])
            require(abs(ap - expected) < 1e-12, "Sample average precision")
        elif name == "census":
            for i in np.unique([0, positives // 2, positives - 1]):
                g = sum(row["above"][i] for row in day_counts)
                e = sum(row["equal"][i] for row in day_counts)
                require(
                    (g, e) == tuple(threshold_summary(test, {"threshold": tags[i]})),
                    "Census rank mismatch",
                )
    if original is not None:
        sc, day_ids = original
        original_tagged = tagged[masked(tf, "sample")]
        original_tags = sc[original_tagged]
        rows = [
            dict(day=d, **rank_day(sc[day_ids == d], original_tags, controls[:1])) for d in days
        ]
        ledger["original"] = dict(tags=original_tags.tolist(), days=rows)
    return ledger


def run(scratch, out):
    cache = scratch / "evaluation"
    info = json.loads((cache / "complete.json").read_bytes())
    require(
        not info["inputs"]["pilot"] and info["inputs"]["names"] == list(NAMES),
        "Census run required",
    )
    coverage = info["coverage"]
    parts = cache / "scores"
    for row in coverage[14:]:
        for name, digest in row["hashes"].items():
            require(sha(parts / name) == digest, name)
    weights = cache / "models"
    require(not out.exists(), "Choose a fresh evidence directory")
    out.mkdir(parents=True)
    for name, meta in info["models"].items():
        path = weights / (name + (".json" if name == "tree" else ".npz"))
        require(sha(path) == meta["sha"], "Changed weights")
        shutil.copyfile(path, out / path.name)
    save(out / "run.json", info)
    sampled_events, manifest = sampled()
    tags = sampled_events.filter((pl.col("label") == 1) & (pl.col("timestamp") >= 21 * DAY))
    require(tags.height == 50, "Test inventory")
    tag_ids = [
        dict(id=str(i), day=int(t // DAY), tick=t)
        for i, t in tags.select("event_id", "timestamp").iter_rows()
    ]

    def flags(d):
        values = np.fromfile(parts / f"flags{d:02d}.u8", dtype=np.uint8)
        require(len(values) == coverage[d]["rows"], "Flag file length")
        return values

    vf = np.concatenate([flags(d) for d in range(14, 21)])
    tf = np.concatenate([flags(d) for d in range(21, 30)])
    require(len(vf) == 47686891 and len(tf) == 66599593, "Census totals")
    train_n = manifest["population_counts"]["train"]
    require(
        np.array_equal(np.flatnonzero(tf & TAG) + train_n + len(vf), tags["event_id"].to_numpy()),
        "Test tag identity",
    )
    for pop, total, part in [(vf, train_n, "validation"), (tf, train_n + len(vf), "test")]:
        actual = np.flatnonzero(pop & SAMPLE) + total
        stored = pl.read_parquet(JOINT / (part + ".parquet"))
        require(np.array_equal(actual, stored["event_id"].to_numpy()), "Unaligned sample")
    intervals = {}
    start = 0
    for d in range(21, 30):
        n = coverage[d]["rows"]
        intervals[d] = slice(start, start + n)
        start += n

    def read(model_id, low, high):
        cols = []
        for d in range(low, high):
            n = coverage[d]["rows"]
            path = parts / f"scores{d:02d}.f32"
            require(path.stat().st_size == n * len(NAMES) * 4, "Incorrect score file size")
            cols.append(np.memmap(path, mode="r", dtype="<f4", offset=model_id * n * 4, shape=(n,)))
        return np.concatenate(cols)

    sampled_val = pl.read_parquet(JOINT / "validation.parquet")
    sampled_test = pl.read_parquet(JOINT / "test.parquet")
    data = dict(tags=tag_ids, models={})
    for j, name in enumerate(NAMES):
        print("Ranking", name, flush=True)
        vv = read(j, 14, 21)
        tt = read(j, 21, 30)
        cut = original = None
        if name.startswith("thin-"):
            key = name.removeprefix("thin-")
            cut = cutoff(sampled_val[key].to_numpy(), "original")
            require(
                cut["threshold"] == V3["models"][key]["rule"]["threshold"] and cut["inclusive"],
                "Frozen rule changed",
            )
            original = (sampled_test[key].to_numpy(), sampled_test["timestamp"].to_numpy() // DAY)
        data["models"][name] = ranking(name, vv, tt, vf, tf, intervals, cut, original)
        del vv, tt
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    (out / "rank_ledger.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    from verify import summarize

    save(out / "summary.json", summarize(info, data))
    from examples import make

    make(cache, out)
    save(out / "digests.json", {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()})
    from verify import verify

    verify(out)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("scratch", type=Path)
    a.add_argument("--out", type=Path, default=HERE / "results")
    args = a.parse_args()
    run(args.scratch, args.out)
