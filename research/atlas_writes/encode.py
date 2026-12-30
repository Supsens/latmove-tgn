"""Sample independent write schedules, keeping the original supervised query stream."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "atlas_continuous"))
from census import DAY, TIMELINES, require, sampled, save, sha
from history import Encoded, K, Reader, vectorize

HERE = Path(__file__).resolve().parent
DRAWS = tuple(range(1, 13))
SPLITS = ("train", "validation", "test")
POPULATIONS = (101469323, 47686891, 66599593)
SIZES = (100598, 100052, 250050)
TAGS = (598, 52, 50)
FIELDS = ("id", "tick", "src", "dst", "auth", "logon", "fail")
FIRST = np.cumsum((0, *POPULATIONS))
CUT = np.cumsum((0, *SIZES))
BRANCHES = ("blind", "retained")


def digest(values):
    return hashlib.sha256(np.asarray(values, dtype="<u4").tobytes()).hexdigest()


def masks(positive, draw):
    """Use count-only constants for the blind selection, including the total volume."""
    plans = {k: [] for k in BRANCHES}
    trace = {}
    for j, split in enumerate(SPLITS):
        rng = np.random.default_rng(np.random.SeedSequence([20261212, draw, j]))
        sampled_ids = rng.choice(POPULATIONS[j], size=SIZES[j], replace=False, shuffle=True)
        blind = (sampled_ids + FIRST[j]).astype(np.uint32)
        pos = positive[(positive >= FIRST[j]) & (positive < FIRST[j + 1])]
        require(len(pos) == TAGS[j], "Tag population")
        flags = np.isin(blind, pos)
        forced = np.concatenate((pos, blind[~flags][: SIZES[j] - len(pos)]))
        b, f = np.sort(blind), np.sort(forced)
        for k, v in zip(BRANCHES, (b, f), strict=True):
            require(len(v) == SIZES[j] and np.all(v[1:] > v[:-1]), "Duplicate selection")
            plans[k].append(v)
        replaced = len(np.setdiff1d(b, f, assume_unique=True))
        require(replaced == len(pos) - flags.sum(), "Coupling")
        trace[split] = dict(
            blind=digest(b), retained=digest(f), hits=int(flags.sum()), replaced=replaced
        )
    return {k: np.concatenate(v) for k, v in plans.items()}, trace


def get_targets():
    original, manifest = sampled()
    require(
        [manifest["population_counts"][s] for s in SPLITS] == list(POPULATIONS),
        "Expected populations",
    )
    identities = original["event_id"].to_numpy().astype(np.uint32)
    labels = original["label"].to_numpy().astype(bool)
    require(int(labels.sum()) == sum(TAGS), "Expected tag pool")
    return original, identities, labels


def choose_rows(frame, ids):
    ix = np.searchsorted(frame["id"].to_numpy(), ids)
    selected = frame[ix]
    np.testing.assert_array_equal(selected["id"].to_numpy(), ids)
    return selected


def collect(root, scratch):
    reader = Reader(root)
    from census import PINS

    require(reader.info["auth"]["sha256"] == PINS["auth.txt.gz"], "Unknown archive")
    original, ids, tags = get_targets()
    require(reader.info["auth"]["unambiguous_ids"] == ids[tags].tolist(), "Different tags")
    bits = [ids]
    for draw in DRAWS:
        plan, _ = masks(ids[tags], draw)
        bits.append(plan["blind"])
    # Every retained write is either a blind write or a tagged query.
    keep = np.unique(np.concatenate(bits))
    del bits
    pieces = []
    cursor = prior = 0
    for j in TIMELINES:
        for part in reader.parts("auth", j):
            ordinal = part["id"].to_numpy()
            require(np.array_equal(ordinal, np.arange(prior, prior + len(ordinal))), "Census order")
            prior += len(ordinal)
            stop = int(np.searchsorted(keep, prior))
            if stop > cursor:
                pieces.append(part[keep[cursor:stop] - ordinal[0]].select(FIELDS))
            cursor = stop
    require(cursor == len(keep) and prior == sum(POPULATIONS), "Missing observations")
    combined = pl.concat(pieces, rechunk=True)
    np.testing.assert_array_equal(combined["id"].to_numpy(), keep)
    ref = reader.normalize(original).select(FIELDS)
    np.testing.assert_array_equal(choose_rows(combined, ids).to_numpy(), ref.to_numpy())
    scratch.mkdir(parents=True, exist_ok=False)
    dest = scratch / "records.parquet"
    combined.write_parquet(dest, compression="zstd")
    save(
        scratch / "inputs.json",
        dict(
            census=reader.info["auth"]["sha256"],
            writerUnion=sha(dest),
            ids=digest(keep),
            records=len(keep),
            targets=digest(ids),
            encoding=sha(Path(__file__)),
        ),
    )


def read_sources(scratch):
    inventory = json.loads((scratch / "inputs.json").read_bytes())
    path = scratch / "records.parquet"
    require(inventory["writerUnion"] == sha(path), "Writer observations changed")
    require(inventory["encoding"] == sha(Path(__file__)), "Encoding changed")
    frame = pl.read_parquet(path)
    require(digest(frame["id"].to_numpy()) == inventory["ids"], "Writer set changed")
    _, ids, flags = get_targets()
    return frame, choose_rows(frame, ids), flags, inventory


def histories(target, writers):
    """Sort writer views once. A query cannot write simply by being scored."""
    s, d, tick, auth, logon, fail = (
        writers[k].to_numpy() for k in ("src", "dst", "tick", "auth", "logon", "fail")
    )
    n = len(target)
    remote = np.flatnonzero(s != d).astype(np.int32)
    row = np.concatenate((np.arange(len(writers), dtype=np.int32), remote))
    host = np.concatenate((s, d[remote]))
    loop = s == d
    role = np.concatenate(((~loop).astype(np.int8), -np.ones(len(remote), dtype=np.int8)))
    timed = (host.astype(np.uint64) << 32) | tick[row].astype(np.uint64)
    order = np.lexsort((row, role, loop[row], fail[row], logon[row], auth[row], timed))
    stamp = timed[order]
    stamp_host = stamp >> 32
    query = target.select("src", "dst").to_numpy().reshape(-1).astype(np.uint64)
    query_tick = target["tick"].to_numpy()
    lower = np.searchsorted(stamp_host, query)
    upper = np.searchsorted(stamp, (query << 32) | np.repeat(query_tick, 2).astype(np.uint64))
    take = np.maximum(lower, upper - K)[:, None] + np.arange(K)
    valid = take < upper[:, None]
    view = order[np.minimum(take, len(order) - 1)]
    index = np.where(valid, row[view] + n, -1).astype(np.int32).reshape(n, 2, K)
    direction = np.where(valid, role[view], 0).astype(np.int8).reshape(n, 2, K)
    features = np.vstack([vectorize(f, np.zeros((len(f), 4))) for f in (target, writers)])
    time = np.concatenate((query_tick, tick)).astype(np.int64)
    ids = np.concatenate((target["id"].to_numpy(), writers["id"].to_numpy()))
    require(
        np.all(
            time[index[index >= 0]] < np.broadcast_to(time[:n, None, None], index.shape)[index >= 0]
        ),
        "Future input",
    )
    return Encoded(features, time, index, direction, ids)


def check_histories(target, writers, enc, indices):
    """Independent chronological pass with one ordered four-slot list per host."""
    indices = np.unique(indices)
    q = target[indices].select("tick", "src", "dst").iter_rows()
    positions = iter(
        enumerate(writers.select("tick", "src", "dst", "auth", "logon", "fail").iter_rows())
    )
    pending = next(positions, None)
    state = {}

    def insert(host, key):
        prior = state.setdefault(host, [])
        prior.append(key)
        prior.sort()
        if len(prior) > K:
            prior.pop(0)

    count = len(target)
    for qi, (t, source, destination) in zip(indices, q, strict=True):
        while pending is not None and pending[1][0] < t:
            i, (a, u, v, auth, logon, fail) = pending
            key = (a, auth, logon, fail, u == v)
            insert(u, (*key, int(u != v), count + i))
            if u != v:
                insert(v, (*key, -1, count + i))
            pending = next(positions, None)
        for j, host in enumerate((source, destination)):
            expected = [(x[-1], x[-2]) for x in state.get(host, [])]
            actual = [
                (int(x), int(role))
                for x, role in zip(enc.index[qi, j], enc.role[qi, j], strict=True)
                if x >= 0
            ]
            require(actual == expected, f"Incorrect endpoint messages for query {qi}")
    return len(indices)


def describe(enc, targets, positive):
    ids = np.flatnonzero(targets["tick"].to_numpy() >= 21 * DAY)
    tags = np.isin(targets["id"].to_numpy()[ids], positive)
    idx = enc.index[ids]
    seen = (idx >= 0) & np.isin(enc.event[idx], positive)
    out = {}
    for group, take in [("tagged", tags), ("unmatched", ~tags)]:
        out[group] = {}
        for j, name in enumerate(("source", "destination")):
            subset = idx[take, j]
            valid = subset >= 0
            ages = enc.time[ids[take], None] - enc.time[subset]
            out[group][name] = dict(
                filled=int(valid.sum()),
                earlierTagged=int(seen[take, j].sum()),
                withTag=int(seen[take, j].any(axis=1).sum()),
                age=float(np.median(ages[valid])) if valid.any() else None,
            )
    return out
