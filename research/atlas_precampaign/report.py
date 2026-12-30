"""Reduce the raw forecast arrays to daily ranks, tie counts and decisions."""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
from pathlib import Path

import numpy as np
from forecast import HERE, NAMES, SEEDS, check, save, sha
from measures import summarize
from run import Stream, contract


def read(p):
    return json.loads(p.read_bytes())


def map_array(path, meta, count):
    n = meta["remote"]
    check(sha(path) == meta["scores"], "Score digest")
    check(path.stat().st_size == 4 * count * n, "Score shape")
    if not n:
        return np.empty((count, 0), dtype=np.float32)
    return np.memmap(path, dtype="<f4", mode="r", shape=(count, n))


def cut(values, cap):
    check(0 < cap <= len(values), "Calibration too short")
    at = len(values) - cap
    threshold = float(np.partition(values, at)[at])
    above = int(np.sum(values > threshold))
    equal = int(np.sum(values == threshold))
    inclusive = above + equal <= cap
    return dict(
        score=threshold,
        above=above,
        equal=equal,
        inclusive=inclusive,
        alerts=above + equal * inclusive,
    )


def counts(values, landmarks, flags, policy):
    check(np.isfinite(values).all() and (values >= 0).all(), "Nonfinite or negative")
    order = np.sort(values)
    level = np.array(landmarks, dtype=np.float32)
    left = np.searchsorted(order, level)
    right = np.searchsorted(order, level, side="right")
    above = len(order) - right
    equal = right - left
    high = values > policy["score"]
    boundary = values == policy["score"]
    alert = (high | boundary) if policy["inclusive"] else high
    return dict(
        above=above.tolist(),
        equal=equal.tolist(),
        high=int(high.sum()),
        boundary=int(boundary.sum()),
        alerts=np.bincount(flags[alert], minlength=4).tolist(),
    )


def reduce(storage, complete):
    cal = complete["calibration"]
    values = map_array(storage / "calibration.f32", cal, len(NAMES))
    cap = cal["remote"] // 1000
    check(np.isfinite(values).all() and (values >= 0).all(), "Calibration scores")
    policies = {name: cut(values[j], cap) for j, name in enumerate(NAMES)}
    records = complete["days"]
    tags = [r for day in records for r in day["references"]]
    amb = [r for day in records for r in day["ambiguous"]]
    landmarks = {
        name: sorted({r["scores"][j] for r in tags + amb}, reverse=True)
        for j, name in enumerate(NAMES)
    }
    daily = []
    for day in records:
        key = f"d{day['period']['day']:02d}"
        values = map_array(storage / (key + ".f32"), day, len(NAMES))
        flag_file = storage / (key + ".u8")
        check(sha(flag_file) == day["flags"], "Exposure digest")
        flags = np.fromfile(flag_file, dtype=np.uint8)
        check(len(flags) == day["remote"] and (flags < 4).all(), "Exposure array")
        for r in day["references"] + day["ambiguous"]:
            q = r["row"]
            check(r["scores"] == values[:, q].tolist(), "Misaligned tag")
            check(r["newSource"] + 2 * r["newDestination"] == flags[q], "Cold host mismatch")
        evidence = {
            name: counts(values[j], landmarks[name], flags, policies[name])
            for j, name in enumerate(NAMES)
        }
        daily.append(
            dict(
                meta={k: v for k, v in day.items() if k not in ("references", "ambiguous")},
                exposure=np.bincount(flags, minlength=4).tolist(),
                models=evidence,
            )
        )
        print(key, day["remote"], flush=True)
    return dict(
        calibration=cal,
        cap=cap,
        policies=policies,
        references=tags,
        ambiguous=amb,
        levels=landmarks,
        daily=daily,
        names=list(NAMES),
    )


def publish(stream, storage, out):
    check(not out.exists(), "Use a new output directory")
    complete = read(storage / "complete.json")
    check(complete["definition"] == contract(stream), "Production definition")
    check(sha(storage / "fit.json") == complete["fit"], "Fit digest")
    fit = read(storage / "fit.json")
    check(not fit["pilot"], "No pilot")
    book = reduce(storage, complete)
    result = summarize(book)
    for name in NAMES:
        e = result["full"][name]
        print(name, "AP", e["ap"], "alerts", e["alerts"], "hits", e["hits"])
    for seed in SEEDS:
        path = storage / f"graph-{seed}.npz"
        check(sha(path) == fit["models"][str(seed)]["sha"], "Weight hash")
    out.mkdir(parents=True)
    for seed in SEEDS:
        shutil.copyfile(storage / f"graph-{seed}.npz", out / f"graph-{seed}.npz")
    (out / "ranks.json.gz").write_bytes(
        gzip.compress(
            json.dumps(book, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
            mtime=0,
        )
    )
    save(out / "summary.json", result)
    save(
        out / "receipt.json",
        dict(
            definition=complete["definition"],
            fit=fit,
            scoring=sha(storage / "complete.json"),
            ledger=sha(out / "ranks.json.gz"),
            report=sha(HERE / "report.py"),
            measures=sha(HERE / "measures.py"),
            summary=sha(out / "summary.json"),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inventory", type=Path)
    p.add_argument("storage", type=Path)
    p.add_argument("--out", type=Path, default=HERE / "results")
    args = p.parse_args()
    publish(Stream(args.inventory), args.storage, args.out)
