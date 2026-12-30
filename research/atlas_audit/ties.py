"""Reverse only the last historical tie key, keeping both weights and rules frozen."""

# ruff: noqa: E402
import argparse
import base64
import gzip
import json
import os
import sys
import time
from pathlib import Path

for name in ["POLARS_MAX_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"]:
    os.environ[name] = "1"
HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "atlas_continuous"
sys.path.insert(0, str(SOURCE))

import numpy as np
import polars as pl
import torch
from census import DAY, JOINT, PINS, V3, require, sampled, sha
from detectors import NAMES, configure, restored
from history import Carry, FlowWindow, Reader, vectorize

DESIGN = "dfd1d45b9c03e33f4f0a6b775959965e5b9bbe3bc6cf887c68c4c7b16ed0b5d8"
FIELDS = ("id", "tick", "src", "dst", "auth", "logon", "fail")
ORDER, MEMBERS, INPUT, MULTISET = (1, 2, 4, 8)
CHUNK = 4096


def pack(array, dtype):
    data = np.asarray(array, dtype=dtype).tobytes()
    return base64.b64encode(data).decode("ascii")


def ordered_pair(f, x, carries):
    t = f["tick"].to_numpy()
    # Reversing the within-second input order reverses the stable sort's final key.
    # Time, host, category, failure, loop and role retain their existing precedence.
    perm = np.lexsort((-np.arange(len(t), dtype=np.int32), t))
    require(np.array_equal(perm[perm], np.arange(len(t))), "Invalid reversal")
    left = carries[0].encode(f, x)
    right = carries[1].encode(f[perm], x[perm])
    require(np.array_equal(left.role, right.role[perm]), "Changed prior roles")
    require(np.array_equal(left.index < 0, right.index[perm] < 0), "Changed occupancy")
    return left, right, perm


def state_matches(carry, anchor):
    for key in ("host", "ids", "tick", "low", "role", "x", "last"):
        np.testing.assert_array_equal(getattr(carry, key), anchor[key], err_msg=key)


def warm(reader, stop, anchor):
    """Reconstruct both terminal states without re-encoding unrelated earlier rows."""
    boundary = np.full(len(reader.names), np.iinfo(np.uint32).max, dtype=np.uint32)
    np.minimum.at(boundary, anchor["host"], anchor["tick"].astype(np.uint32))
    states = (Carry(), Carry())
    total = selected = 0
    for j in range(stop):
        rows = []
        for frame in reader.parts("auth", j):
            require(
                np.array_equal(frame["id"].to_numpy(), np.arange(total, total + len(frame))),
                "Warm-up ordinals",
            )
            total += len(frame)
            # Every pre-cutoff event has at least four strictly later competitors
            # at that endpoint. Keep the entire earliest retained second at each.
            oldest = np.minimum(*(boundary[frame[k].to_numpy()] for k in ("src", "dst")))
            ix = np.flatnonzero(frame["tick"].to_numpy() >= oldest)
            if len(ix):
                rows.append(frame[ix])
        if not rows:
            continue
        selected += sum(len(f) for f in rows)
        f = pl.concat(rows)
        pairs = f.select("src", "dst").unique()
        floor = int(f["tick"][0]) - 1800
        ceiling = int(f["tick"][-1])
        flows = [reader.empty]
        for k in range(max(0, j - 1), j + 1):
            for frame in reader.parts("flows", k):
                candidates = frame.filter(pl.col("end").is_between(floor, ceiling, closed="left"))
                flows.append(
                    candidates.join(pairs, on=["src", "dst"], how="semi").select(
                        reader.empty.columns
                    )
                )
        window = FlowWindow(pl.concat(flows))
        values = window.lookup(*(f[k].to_numpy() for k in ("src", "dst", "tick")))
        ordered_pair(f, vectorize(f, values), states)
        del window, flows
    state_matches(states[0], anchor)
    print("warm-up verified", selected, "of", total, "observations retained", flush=True)
    return states, total


def restore(reader, scratch, info):
    state = scratch / "evaluation/state20"
    meta = json.loads((state / "state.json").read_bytes())
    require(meta["coverage"] == info["coverage"][:21], "Wrong day-20 checkpoint")
    require(sha(state / "completions.parquet") == meta["flow"], "Completion state")
    require(sha(state / "context.npz") == meta["context"], "Host state")
    with np.load(state / "context.npz", allow_pickle=False) as anchor:
        states, n = warm(reader, 84, anchor)
    require(n == meta["cursor"] == 149156214, "Prior population")
    reader.next_window = 84
    reader.past = pl.read_parquet(state / "completions.parquet")
    return states, n


def signature(messages):
    require(messages.shape[1:] == (2, 4, 33) and messages.dtype == np.float32, "Message schema")
    return np.ascontiguousarray(messages).view("V132")[..., 0]


def differences(left, right, perm):
    def ids(enc, index):
        return np.where(index < 0, np.uint32(2**32 - 1), enc.event[index])

    a = ids(left, left.index)
    b = ids(right, right.index[perm])
    changed = (a != b).any((1, 2))
    members = (np.sort(a, axis=2) != np.sort(b, axis=2)).any((1, 2))
    bits = changed.astype(np.uint8) * ORDER + members.astype(np.uint8) * MEMBERS
    indices = np.flatnonzero(changed)
    for p in range(0, len(indices), CHUNK):
        idx = indices[p : p + CHUNK]
        aa = left.gather(idx)[1]
        bb = right.gather(perm[idx])[1]
        # Only prior flow channels can change in a given message slot.
        require(np.array_equal(aa[..., :-6], bb[..., :-6]), "Authentication changed")
        require(np.array_equal(aa[..., -2:], bb[..., -2:]), "Time or role changed")
        x, y = signature(aa), signature(bb)
        diff = (x != y).any((1, 2))
        mix = (np.sort(x, axis=2) != np.sort(y, axis=2)).any((1, 2))
        require(np.all(members[idx][mix]), "Permutation incorrectly counted as changed content")
        bits[idx[diff]] |= INPUT
        bits[idx[mix]] |= MULTISET
    return bits


def models_for(base, pilot):
    models, pins = {}, {}
    for name in NAMES:
        if "-joint-" not in name:
            continue
        if name.startswith("thin-"):
            key = name.removeprefix("thin-")
            path = JOINT / (key + ".npz")
            digest = V3["models"][key]["sha256"]
        elif not pilot:
            path = base / (name + ".npz")
            digest = json.loads((base / "run.json").read_bytes())["models"][name]["sha"]
        else:
            continue
        models[name] = restored(path, digest)
        pins[name] = digest
    return models, pins


@torch.inference_mode()
def predictions(models, rep, ids):
    values = np.empty((len(models), len(ids)), dtype="<f4")
    for pos in range(0, len(ids), CHUNK):
        part = slice(pos, pos + CHUNK)
        data = tuple(torch.from_numpy(v) for v in rep.gather(ids[part]))
        for j, model in enumerate(models.values()):
            values[j, part] = torch.sigmoid(model(*data)).numpy()
    require(np.isfinite(values).all(), "Invalid scores")
    return values


def run(scratch, base, pilot, output):
    start = time.monotonic()
    require(sha(HERE / "TIE_DESIGN.md") == DESIGN, "Design")
    require(pilot or not output.exists(), "Choose a new output folder")
    pins = configure()
    reader = Reader(scratch, pilot)
    models, weights = models_for(base, pilot)
    events, _ = sampled()
    scores = scratch / ("benchmark" if pilot else "evaluation") / "scores"
    auth = reader.info["auth"]
    inventories = {k: sha(scratch / k / "inventory.json") for k in ("auth", "flows")}
    source_names = ("history.py", "census.py", "detectors.py", "replay.py")
    code = {k: sha(SOURCE / k) for k in source_names}
    if pilot:
        selected = events.filter(pl.col("event_id") < auth["rows"])
        rank_digest = None
    else:
        require(all(r["sha256"] == PINS[r["file"]] for r in reader.info.values()), "Publisher")
        info = json.loads((base / "run.json").read_bytes())
        require(sha(base / "run.json") == sha(scratch / "evaluation/complete.json"), "Run identity")
        require(info["inputs"]["files"] == inventories, "Different source inventories")
        require(info["inputs"]["code"] == code and pins == info["inputs"]["pins"], "Replay code")
        require(info["inputs"]["names"] == list(NAMES), "Panel order")
        rank_digest = sha(base / "rank_ledger.json.gz")
        require(
            rank_digest == json.loads((base / "digests.json").read_bytes())["rank_ledger.json.gz"],
            "Changed ledger",
        )
        selected = events.filter(pl.col("timestamp") >= 21 * DAY)
        require(len(selected) == 250050 and selected["label"].sum() == 50, "Test targets")
    reference = reader.normalize(selected)
    anchors = reference["id"].to_numpy()
    observed = reference.select(FIELDS).to_numpy()
    known_flow = reference.select(V3["flow"]).to_numpy()
    thin = np.empty((len(models), len(anchors)), "<f4")
    forward = np.empty_like(thin)
    reverse = np.empty_like(thin)
    flags = np.zeros(len(anchors), np.uint8)
    history = (Carry(), Carry())
    cursor = matched = 0
    if not pilot:
        history, cursor = restore(reader, scratch, info)
        print("History seconds", round(time.monotonic() - start, 2), flush=True)
    log = []
    for d in [0] if pilot else range(21, 30):
        lo = cursor
        active = d >= 21 or pilot
        counts = np.zeros(16, np.int64)
        for window in range(4 * d, 4 * d + 4):
            flow = reader.window(window)
            for f in reader.chunks(window):
                ids = f["id"].to_numpy()
                require(np.array_equal(ids, np.arange(cursor, cursor + len(f))), "Ordinal")
                cursor += len(f)
                require(f["tick"][0] // DAY == d == f["tick"][-1] // DAY, "Day alignment")
                values = flow.lookup(*(f[k].to_numpy() for k in ("src", "dst", "tick")))
                x = vectorize(f, values)
                a, b, perm = ordered_pair(f, x, history)
                if not active:
                    continue
                bits = differences(a, b, perm)
                counts += np.bincount(bits, minlength=16)
                end = int(np.searchsorted(anchors, cursor))
                if end > matched:
                    span = slice(matched, end)
                    ix = anchors[span] - int(ids[0])
                    np.testing.assert_array_equal(f[ix].select(FIELDS).to_numpy(), observed[span])
                    np.testing.assert_array_equal(values[ix], known_flow[span])
                    forward[:, span] = predictions(models, a, ix)
                    reverse[:, span] = predictions(models, b, perm[ix])
                    flags[span] = bits[ix]
                    matched = end
            del flow
        require(cursor - lo == auth["counts"][d], "Daily population")
        if active:
            path = scores / f"scores{d:02d}.f32"
            digest = sha(path)
            if not pilot:
                require(info["coverage"][d]["hashes"][path.name] == digest, "Cached scores")
            mem = np.memmap(path, dtype="<f4", mode="r", shape=(len(NAMES), cursor - lo))
            first, stop = np.searchsorted(anchors, [lo, cursor])
            take = anchors[first:stop] - lo
            require(stop == matched and int(counts.sum()) == cursor - lo, "Sampling")
            for j, key in enumerate(models):
                thin[j, first:stop] = mem[NAMES.index(key), take]
            del mem
            log.append(
                dict(
                    day=d,
                    first=lo,
                    rows=cursor - lo,
                    sampled=len(take),
                    histogram=counts.tolist(),
                    score_hash=digest,
                )
            )
        print(
            "day",
            d,
            "rows",
            cursor,
            "sample",
            matched,
            "elapsed",
            round(time.monotonic() - start, 2),
            flush=True,
        )
    require(cursor == auth["rows"] and matched == len(anchors), "Dropped rows")
    require(
        np.array_equal(forward[:, flags & INPUT == 0], reverse[:, flags & INPUT == 0]),
        "Changed score with identical ordered input",
    )
    delta = float(np.abs(thin - forward).max())
    require(delta < 1e-6, "Score control mismatch")
    if pilot:
        rebuilt, n = warm(reader, 4, vars(history[0]))
        require(n == cursor, "Pilot replay")
        state_matches(rebuilt[1], vars(history[1]))
        print("histogram", log[0]["histogram"])
        print("sample histogram", np.bincount(flags, minlength=16).tolist())
        print(
            "max layout discrepancy",
            delta,
            "max reversed discrepancy",
            float(np.abs(reverse - forward).max()),
        )
        return
    payload = dict(
        design=DESIGN,
        code=sha(Path(__file__)),
        main=rank_digest,
        run=sha(base / "run.json"),
        weights=weights,
        observations=log,
        ids=pack(np.diff(anchors, prepend=0), "<u4"),
        flags=pack(flags, "u1"),
        scores={},
    )
    for j, key in enumerate(models):
        x, a, b = [z[j].view("<u4") for z in (thin, forward, reverse)]
        payload["scores"][key] = dict(
            original=pack(x, "<u4"), layout=pack(a ^ x, "<u4"), order=pack(b ^ a, "<u4")
        )
    output.mkdir(parents=True)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    (output / "ledger.json.gz").write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    from check_ties import verify

    verify(output, base, write=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch", type=Path)
    p.add_argument("--base", type=Path, default=SOURCE / "results")
    p.add_argument("--out", type=Path, default=HERE / "results")
    p.add_argument("--pilot", action="store_true")
    args = p.parse_args()
    run(args.scratch, args.base, args.pilot, args.out)
