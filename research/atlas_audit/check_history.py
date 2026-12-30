"""Read-only historical audit against archived LANL sample and extracted pilot."""

# ruff: noqa: E402

import argparse
import os
import sys
from collections import defaultdict, deque
from itertools import pairwise
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[key] = "1"

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "research" / d) for d in ("atlas_continuous", "atlas_factorial", "atlas_writes")
]
from census import V3, sampled
from encode import histories
from history import Carry, Reader, vectorize
from score import WriterIndex


def flow_by_time(entries, events):
    """Walk completions in timestamp order. Expire on each pair's next read."""
    rows = entries.select("end", "src", "dst", "bytes", "tcp", "udp").sort("end").iter_rows()
    pending = next(rows, None)
    counts = defaultdict(lambda: [0, 0, 0])
    active = defaultdict(deque)
    result = np.empty((len(events), 4))
    for i, (t, a, b) in enumerate(events.select("tick", "src", "dst").iter_rows()):
        while pending is not None and pending[0] < t:
            end, x, y, size, tcp, udp = pending
            totals = counts[x, y]
            totals[0] += size
            totals[1] += tcp
            totals[2] += udp
            active[x, y].append((end, size, tcp, udp))
            pending = next(rows, None)
        values = active[a, b]
        totals = counts[a, b]
        while values and values[0][0] < t - 1800:
            _, size, tcp, udp = values.popleft()
            totals[0] -= size
            totals[1] -= tcp
            totals[2] -= udp
        n = len(values)
        result[i] = (n, totals[0], totals[1] / max(1, n), totals[2] / max(1, n))
    return result


def online(f, selection, descending=False):
    """Reference by second. No indices into a later record are ever issued."""
    order = -1 if descending else 1
    rows = list(f.select("tick", "src", "dst", "auth", "logon", "fail").iter_rows())
    index = np.full((len(f), 2, 4), -1, dtype=np.int32)
    role = np.zeros(index.shape, dtype=np.int8)
    history = defaultdict(lambda: deque(maxlen=4))
    pending = defaultdict(list)
    for i, (t, a, b, auth, logon, fail) in enumerate(rows):
        if i and t > rows[i - 1][0]:
            for host, bucket in pending.items():
                history[host].extend((row * order, r) for _, r, row in sorted(bucket))
            pending.clear()
        for side, host in enumerate((a, b)):
            for pos, (prev, r) in enumerate(history[host]):
                assert rows[prev][0] < t
                index[i, side, pos] = prev
                role[i, side, pos] = r
        if selection[i]:
            key = (auth, logon, fail, a == b)
            pending[a].append((key, int(a != b), i * order))
            if a != b:
                pending[b].append((key, -1, i * order))
    return index, role


def continuous(events, flow):
    ids = events["id"].to_numpy()
    target, labels = online(events, np.ones(len(events), bool))
    times = events["tick"].to_numpy()
    boundaries = np.unique(np.searchsorted(times, times[::37619], "left"))
    parts = [*boundaries, len(times)]
    carry = Carry()
    features = vectorize(events, flow)
    for low, high in pairwise(parts):
        block = slice(int(low), int(high))
        enc = carry.encode(events[block], features[block], flow[block])
        idx = enc.index
        np.testing.assert_array_equal(idx >= 0, target[block] >= 0)
        np.testing.assert_array_equal(enc.event[idx[idx >= 0]], ids[target[block][idx >= 0]])
        np.testing.assert_array_equal(enc.role, labels[block])
        np.testing.assert_array_equal(enc.meta[idx[idx >= 0], -4:], flow[target[block][idx >= 0]])
    alt, roles = online(events, np.ones(len(events), bool), descending=True)
    np.testing.assert_array_equal(roles, labels)
    changed, reordered = [], 0
    for i in np.flatnonzero((alt != target).any((1, 2))):
        reordered += 1
        if any(
            sorted(map(tuple, features[alt[i, j], -4:]))
            != sorted(map(tuple, features[target[i, j], -4:]))
            for j in (0, 1)
        ):
            changed.append(i)
    print(
        "all writes",
        len(events),
        "ordered ties changed",
        reordered,
        "joint flow multisets changed",
        len(changed),
        flush=True,
    )
    if changed:
        days = (times[changed] // 86400).tolist()
        print(
            "changed joint inputs by split",
            [sum(a <= d < b for d in days) for a, b in [(0, 14), (14, 21), (21, 30)]],
        )


def subsample(events):
    # Independent of positive membership. Use all events as queries.
    write = np.random.default_rng(3105).random(len(events)) < 0.21
    selected = np.flatnonzero(write)
    target, role = online(events, write)
    writer = events[selected]
    ix, signs, mask = WriterIndex(writer).positions(events)
    np.testing.assert_array_equal(mask, target >= 0)
    np.testing.assert_array_equal(signs[mask], role[mask])
    np.testing.assert_array_equal(selected[ix[mask]], target[mask])
    del ix, signs
    encoded = histories(events, writer)
    np.testing.assert_array_equal(encoded.index >= 0, mask)
    np.testing.assert_array_equal(encoded.role, role)
    np.testing.assert_array_equal(selected[encoded.index[mask] - len(events)], target[mask])
    print("both sparse encoders", len(events), "queries", len(writer), "writers", flush=True)


def pilot_checks(folder):
    reader = Reader(folder, pilot=True)
    events = pl.concat(list(reader.chunks(0, limit=17791)))
    starts = pl.concat(list(reader.parts("flows", 0)))
    ref = flow_by_time(starts, events)
    window = reader.window(0)
    observed = window.lookup(*(events[k].to_numpy() for k in ("src", "dst", "tick")))
    np.testing.assert_array_equal(ref, observed)
    sample, _ = sampled()
    subset = reader.normalize(sample.filter(pl.col("event_id") < len(events)))
    ix = subset["id"].to_numpy()
    np.testing.assert_array_equal(observed[ix], subset.select(V3["flow"]).to_numpy())
    np.testing.assert_array_equal(events[ix].to_numpy(), subset.select(events.columns).to_numpy())
    print("pilot flows checked", len(ref), "archived overlaps", len(ix), flush=True)
    del window, starts
    continuous(events, observed)
    subsample(events)


def archive_checks():
    sample, _ = sampled()
    enum = sorted(set(sample["source_host"]) | set(sample["destination_host"]))
    reader = Reader.__new__(Reader)
    reader.host_type = pl.Enum(enum)
    events = reader.normalize(sample)
    flow = sample.select(V3["flow"]).to_numpy()
    continuous(events, flow)
    subsample(events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path)
    options = parser.parse_args()
    if options.pilot:
        pilot_checks(options.pilot)
    archive_checks()
