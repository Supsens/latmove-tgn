"""Sampled writes at full query volume, with an immutable strictly earlier event index."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "atlas_continuous"))
from census import DAY, JOINT, PINS, V3, require, sampled, save, sha
from detectors import SEEDS, configure, restored
from history import AGE_SCALE, WIDTH, K, Reader, vectorize
from reduction import DESIGN, summarize, verify
from report import rank_day

HERE = Path(__file__).resolve().parent
CONT = HERE.parent / "atlas_continuous"
NAMES = tuple(f"{arm}-auth-{s}" for arm in ("thin", "intact") for s in SEEDS)
COLUMNS = ["id", "tick", "src", "dst", "auth", "logon", "fail"]


class WriterIndex:
    """Separate query and write arrays. A query with no earlier messages reads zeros."""

    def __init__(self, writers):
        require(writers["id"].is_sorted() and writers["tick"].is_sorted(), "Writer order")
        require(len(writers) and writers["id"].n_unique() == len(writers), "Writer uniqueness")
        tick, src, dst, auth, logon, fail = (writers[k].to_numpy() for k in COLUMNS[1:])
        self.features = vectorize(writers, np.zeros((len(writers), 4)))
        self.tick = tick.astype(np.int64)
        same = src == dst
        other = np.flatnonzero(~same)
        indices = np.r_[np.arange(len(src)), other].astype(np.int32)
        host = np.r_[src, dst[other]].astype(np.uint64)
        role = np.r_[(~same).astype(np.int8), -np.ones(len(other), np.int8)]
        ordered = (host << 32) | tick[indices].astype(np.uint64)
        perm = np.lexsort(
            (indices, role, same[indices], fail[indices], logon[indices], auth[indices], ordered)
        )
        self.stamp = ordered[perm]
        self.role = role[perm]
        self.indices = indices[perm]
        # Every public host code fits in 16 bits, including hosts absent from the sample.
        require(host.max() < 65536, "Writer host")
        self.lower = np.searchsorted(self.stamp >> 32, np.arange(65536, dtype=np.uint64))

    def positions(self, f):
        src, dst, tick = (f[k].to_numpy() for k in ("src", "dst", "tick"))
        host = np.stack((src, dst), axis=1).astype(np.uint64)
        require(host.max() < 65536 and tick.max() < 2**32, "Overflow")
        stamp = (host << 32) | tick.astype(np.uint64)[:, None]
        stop = np.searchsorted(self.stamp, stamp, "left")
        first = np.maximum(self.lower[host], stop - K)
        at = first[..., None] + np.arange(K)
        mask = at < stop[..., None]
        at[~mask] = 0
        return self.indices[at], self.role[at], mask

    def gather(self, f):
        current = vectorize(f, np.zeros((len(f), 4)))
        rows, roles, mask = self.positions(f)
        lag = f["tick"].to_numpy().astype(np.int64)[:, None, None] - self.tick[rows]
        require(np.all(lag[mask] > 0), "Noncausal writer")
        lag[~mask] = 0
        msg = np.empty((*mask.shape, WIDTH + 2), np.float32)
        msg[..., :-2] = self.features[rows]
        msg[..., -2] = roles
        msg[..., -1] = np.log1p(lag) / AGE_SCALE
        msg[~mask] = 0
        return current, msg, mask


def networks(directory=None):
    models = {}
    receipt = {} if directory is None else json.loads((directory / "run.json").read_bytes())
    for key in NAMES:
        if key.startswith("thin-"):
            stem = key.removeprefix("thin-")
            models[key] = restored(JOINT / (stem + ".npz"), V3["models"][stem]["sha256"])
        elif directory is not None:
            models[key] = restored(directory / (key + ".npz"), receipt["models"][key]["sha"])
    return models


@torch.inference_mode()
def scores(models, current, msg, mask, block=4096):
    items = [torch.from_numpy(x) for x in (current, msg, mask)]
    values = np.empty((len(models), len(current)), np.float32)
    for a in range(0, len(current), block):
        sl = slice(a, a + block)
        given = [x[sl] for x in items]
        for j, model in enumerate(models.values()):
            values[j, sl] = torch.sigmoid(model(*given)).numpy()
    require(np.isfinite(values).all() and values.min() >= 0 and values.max() <= 1, "Score bound")
    return values


def compare(test, predict):
    old = pl.read_parquet(JOINT / "test.parquet")
    require(np.array_equal(old["event_id"].to_numpy(), test["id"].to_numpy()), "ID mismatch")
    from sklearn.metrics import average_precision_score

    y = test["label"].to_numpy()
    result = {}
    for j, key in enumerate(NAMES[:3]):
        name = key.removeprefix("thin-")
        previous = old[name].to_numpy()
        current = predict[j]
        cutoff = V3["models"][name]["rule"]["threshold"]
        row = dict(
            max_score_error=float(np.abs(previous - current).max()),
            decision_changes=int(np.count_nonzero((previous >= cutoff) != (current >= cutoff))),
            ap_error=abs(
                average_precision_score(y, previous) - average_precision_score(y, current)
            ),
            n=len(test),
        )
        require(row["max_score_error"] < 1e-6 and not row["decision_changes"], key)
        require(row["ap_error"] < 1e-12, "Changed AP")
        result[key] = row
    return result


def parity():
    """Pre-census control on all 450,700 retained writers."""
    from census import categories
    from detectors import train
    from history import host_columns

    configure()
    source, _ = sampled()
    canonical = source.rename(
        dict(
            event_id="id",
            timestamp="tick",
            source_host="src",
            destination_host="dst",
            authentication_type="auth",
            logon_type="logon",
        )
    )
    names = sorted(set(canonical["src"]) | set(canonical["dst"]))
    f = host_columns(
        canonical.with_columns(
            categories("auth"),
            categories("logon"),
            (~pl.col("success")).cast(pl.UInt8).alias("fail"),
        ),
        pl.Enum(names),
    )
    index = WriterIndex(f)
    frame, _, enc, _ = train.prepare()
    require(len(frame) == len(f), "Retained rows")
    models = networks()
    predictions = []
    for lo in range(0, len(f), 16384):
        hi = min(lo + 16384, len(f))
        inputs = index.gather(f[lo:hi])
        for a, b in zip(inputs, enc.gather(np.arange(lo, hi)), strict=True):
            np.testing.assert_array_equal(a, b)
        if hi > 200650:
            offset = max(0, 200650 - lo)
            predictions.append(scores(models, *(x[offset:] for x in inputs)))
    print(compare(f[200650:], np.hstack(predictions)))


def score_day(reader, index, models, d, rows):
    output = np.empty((len(models), rows["rows"]), np.float32)
    cursor = 0
    for j in range(4 * d, 4 * (d + 1)):
        for frame in reader.chunks(j):
            ids = frame["id"].to_numpy()
            start = rows["start"] + cursor
            require(np.array_equal(ids, np.arange(start, start + len(ids))), "Query discontinuity")
            for k in range(0, len(frame), 16384):
                batch = frame[k : k + 16384]
                output[:, cursor : cursor + len(batch)] = scores(models, *index.gather(batch))
                cursor += len(batch)
    require(cursor == rows["rows"], "Day size")
    return output


def run(scratch, output):
    require(sha(HERE / "DESIGN.md") == DESIGN, "Local design changed")
    configure()
    base = CONT / "results"
    summary = json.loads((base / "summary.json").read_bytes())
    receipt = json.loads((base / "run.json").read_bytes())
    reader = Reader(scratch)
    require(all(v["sha256"] == PINS[v["file"]] for v in reader.info.values()), "Publisher inputs")
    models = networks(base)
    original, _ = sampled()
    retained = reader.normalize(original)
    test = retained[200650:]
    require((test["tick"].min() // DAY, len(test)) == (21, 250050), "Test")
    test_ids = test["id"].to_numpy().astype(np.int64)
    tag_ids = test_ids[test["label"].to_numpy() == 1]
    require([str(i) for i in tag_ids] == [str(r["id"]) for r in summary["tags"]], "Tag identities")
    index = WriterIndex(retained)
    counts = reader.info["auth"]["counts"]
    require(list(counts) == [row["rows"] for row in summary["coverage"]], "Day sizes changed")
    pins = {
        p.name: sha(p)
        for p in [
            HERE / "score.py",
            HERE / "reduction.py",
            CONT / "census.py",
            CONT / "history.py",
            CONT / "detectors.py",
            CONT / "report.py",
            base / "rank_ledger.json.gz",
            base / "summary.json",
            base / "run.json",
        ]
    }
    require(not output.exists(), "Choose a new output folder")
    cache = scratch / "factorial"
    cache.mkdir(exist_ok=True)
    # Write atomically so a resumed run cannot treat a partial array as complete.
    schedule = {}
    predictions = []
    for d in range(21, 30):
        t0 = time.monotonic()
        row = dict(rows=counts[d], start=sum(counts[:d]), pins=pins, names=list(models))
        path = cache / f"d{d}.json"
        array = path.with_suffix(".npy")
        if path.exists():
            meta = json.loads(path.read_bytes())
            require(meta["inputs"] == row and sha(array) == meta["sha"], "Wrong day cache")
        else:
            block = score_day(reader, index, models, d, row)
            np.save(array, block, allow_pickle=False)
            del block
            meta = dict(inputs=row, sha=sha(array))
            save(path, meta)
        schedule[d] = meta["sha"]
        values = np.load(array, mmap_mode="r", allow_pickle=False)
        left = np.searchsorted(test_ids, [row["start"], row["start"] + row["rows"]])
        ids = test_ids[left[0] : left[1]] - row["start"]
        predictions.append(values[:, ids])
        del values
        print("Day", d, round(time.monotonic() - t0, 1), "s", flush=True)
    query = np.hstack(predictions)
    control = compare(test, query)
    tag_scores = query[:, test["label"].to_numpy() == 1]
    ledger = dict(
        sources=pins,
        design=DESIGN,
        outputs=schedule,
        parity=control,
        fitted=receipt["models"],
        tags=summary["tags"],
        models={},
    )
    for model, key in enumerate(models):
        day_ranks = {"sample": [], "census": []}
        for d in range(21, 30):
            mapped = np.load(cache / f"d{d}.npy", mmap_mode="r", allow_pickle=False)
            x = mapped[model]
            start = sum(counts[:d])
            lo, hi = np.searchsorted(test_ids, [start, start + counts[d]])
            sample = x[test_ids[lo:hi] - start]
            require(np.array_equal(query[model, lo:hi], sample), "Sample alignment")
            for group, arr in [("sample", sample), ("census", x)]:
                day_ranks[group].append(dict(day=d, **rank_day(arr, tag_scores[model], [])))
            del x, mapped
        ledger["models"][key] = dict(scores=tag_scores[model].tolist(), cohorts=day_ranks)
        print("Ranked", key, flush=True)
    raw = json.dumps(ledger, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    result = summarize(ledger)
    output.mkdir(parents=True)
    (output / "ledger.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    save(output / "summary.json", result)
    save(output / "receipt.json", {p.name: sha(p) for p in output.iterdir()})
    verify(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path, nargs="?")
    p.add_argument("--out", type=Path, default=HERE / "results")
    p.add_argument("--parity", action="store_true")
    opts = p.parse_args()
    if opts.parity:
        parity()
    elif opts.scratch is None:
        p.error("Provide a census folder or --parity")
    else:
        run(opts.scratch, opts.out)
