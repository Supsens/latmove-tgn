"""Train before hour 32, calibrate before hour 41, then evaluate through EOF."""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np
import torch
from forecast import (
    CAL,
    DESIGN,
    FIT,
    HERE,
    NAMES,
    Stream,
    check,
    configure,
    marks,
    prepare,
    restore_state,
    restored,
    save,
    sha,
)

DAY = 86400


def contract(stream):
    check(not stream.info["pilot"] and stream.info["vocab_complete"], "Pilot or partial")
    windows = stream.info["windows"]
    check(windows["fit"]["tags"] == windows["calibration"]["tags"] == 0, "Tag during development")
    check(len(stream.info["tags"]) == windows["early"]["tags"] == 700, "Reference population")
    check(not windows["tail"]["tags"] and windows["tail"]["remote"] > 0, "Follow-up time")
    sources = {
        "forecast": HERE / "forecast.py",
        "run": HERE / "run.py",
        "history": HERE.parent / "atlas_continuous/history.py",
        "stream": HERE.parent / "atlas_horizon/horizon.py",
    }
    return dict(
        design=DESIGN,
        code={k: sha(p) for k, p in sources.items()},
        inventory=sha(stream.root / "inventory.json"),
        names=list(NAMES),
        numpy=np.__version__,
        torch=str(torch.__version__),
    )


def split_day(s, day, start, stop):
    for f in s.chunks(day):
        tick = f["tick"].to_numpy()
        a, b = np.searchsorted(tick, [start, stop])
        if a != b:
            yield f[a:b]


def period(s, h, model, storage, key, expected, rows, start, stop, day):
    """Commit all scores in row order with a compact, independent query-position audit."""
    path = storage / f"{key}.f32"
    flags = storage / f"{key}.u8"
    commit = storage / f"{key}.json"
    state = storage / f"{key}.npz"
    expected_meta = dict(expected=expected, rows=rows, begin=start, end=stop, day=day)
    if commit.is_file():
        data = json.loads(commit.read_bytes())
        check(data["period"] == expected_meta and sha(path) == data["scores"], "Mismatched day")
        check(sha(flags) == data["flags"], "Exposure flags changed")
        restore_state(h, state, data["state"])
        return data
    columns = len(NAMES)
    # Store each detector as one contiguous vector to bound the memory of the rank pass.
    out = (
        np.memmap(path, dtype="<f4", mode="w+", shape=(columns, expected))
        if expected
        else np.empty((columns, 0), dtype=np.float32)
    )
    visible = np.empty(expected, dtype=np.uint8)
    if not expected:
        path.write_bytes(b"")
    info = dict(
        period=expected_meta,
        remote=0,
        rows=0,
        unknown=0,
        newSource=0,
        newDestination=0,
        newEither=0,
        references=[],
        ambiguous=[],
        failures=0,
    )
    tags = np.sort(np.asarray(s.info["unambiguous_ids"], dtype=np.int64))
    ambiguous = set(s.info["ambiguous_ids"])
    interest = np.sort(np.r_[tags, np.asarray(sorted(ambiguous), dtype=np.int64)])
    seen = model.states["seen"]
    for f in split_day(s, day, start, stop):
        src, dst = f["src"].to_numpy(), f["dst"].to_numpy()
        q = np.flatnonzero(src != dst)
        index = h.update(f)
        values = model.evaluate(h, index, f, q)
        i = info["remote"]
        out[:, i : i + len(q)] = values.T
        info["rows"] += len(f)
        info["remote"] += len(q)
        info["failures"] += int(f["fail"].to_numpy()[q].sum())
        y = marks(f)[q]
        classes = model.target[y]
        info["unknown"] += int((classes < 0).sum())
        a, b = seen[src[q]], seen[dst[q]]
        visible[i : i + len(q)] = (~a).astype(np.uint8) | ((~b).astype(np.uint8) << 1)
        info["newSource"] += int((~a).sum())
        info["newDestination"] += int((~b).sum())
        info["newEither"] += int((~(a & b)).sum())
        # Join annotations only after scoring this block.
        ids = f["id"].to_numpy()
        lo, hi = np.searchsorted(interest, [int(ids[0]), int(ids[-1]) + 1])
        for wanted in interest[lo:hi]:
            k = int(wanted) - int(ids[0])
            j = int(np.searchsorted(q, k))
            if j == len(q) or q[j] != k:
                check(wanted in ambiguous, "Unique tag missing from remote scope")
                continue
            check(ids[q[j]] == wanted, "Position")
            field = "ambiguous" if wanted in ambiguous else "references"
            info[field].append(
                dict(
                    id=int(wanted),
                    tick=int(f["tick"][k]),
                    src=int(src[k]),
                    dst=int(dst[k]),
                    row=i + j,
                    day=day,
                    newSource=not a[j],
                    newDestination=not b[j],
                    unknown=bool(classes[j] < 0),
                    scores=values[j].tolist(),
                )
            )
    check(info["rows"] == rows and info["remote"] == expected, "Period counts")
    if expected:
        out.flush()
    del out
    np.savez_compressed(state, **vars(h.state))
    visible.tofile(flags)
    info.update(scores=sha(path), state=sha(state), flags=sha(flags))
    save(commit, info)
    return info


def run(scratch, storage):
    t = time.monotonic()
    configure()
    s = Stream(scratch)
    spec = contract(s)
    storage.mkdir(exist_ok=True, parents=True)
    definition = storage / "definition.json"
    if definition.exists():
        check(spec == json.loads(definition.read_bytes()), "Different run in scratch")
    else:
        check(not any(storage.iterdir()), "Use an empty folder")
        need = (4 * len(NAMES) + 1) * (
            sum(s.info["remote"]) - s.info["windows"]["fit"]["remote"]
        ) + 2_000_000_000
        check(shutil.disk_usage(storage).free >= need, "Insufficient working space")
        save(definition, spec)

    def elapsed():
        return round(time.monotonic() - t, 2)

    if not (storage / "fit.json").exists():
        prepare(s, storage)
    history, panel = restored(s.info, storage)
    print("Fitted after", elapsed(), "s", flush=True)
    calibration = s.info["windows"]["calibration"]
    val = period(
        s,
        history,
        panel,
        storage,
        "calibration",
        calibration["remote"],
        calibration["rows"],
        FIT,
        CAL,
        FIT // DAY,
    )
    check(not val["references"], "Calibration positives")
    print("Calibration", val["remote"], "after", elapsed(), "s", flush=True)
    days = []
    for d in range(CAL // DAY, len(s.info["counts"])):
        n = s.info["counts"][d]
        remote = s.info["remote"][d]
        if d == CAL // DAY:
            before = s.info["days"][0]
            f = s.info["windows"]["fit"]
            remote -= calibration["remote"] + f["remote"] - before["remote"]
            n -= calibration["rows"] + f["rows"] - before["rows"]
        item = period(
            s, history, panel, storage, f"d{d:02d}", remote, n, max(CAL, d * DAY), (d + 1) * DAY, d
        )
        days.append(item)
        print("Day", d, item["remote"], len(item["references"]), elapsed(), "s", flush=True)
    observed = [z for rec in days for z in rec["references"]]
    check(
        len(observed) == 700 and [z["id"] for z in observed] == s.info["unambiguous_ids"],
        "Published reference mismatch",
    )
    check(
        sum(z["remote"] for z in days)
        == sum(s.info["windows"][k]["remote"] for k in ("early", "tail")),
        "Remote population",
    )
    save(
        storage / "complete.json",
        dict(definition=spec, fit=sha(storage / "fit.json"), calibration=val, days=days),
    )
    print("Complete in", elapsed(), "seconds.")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("scratch", type=Path, help="Private atlas_horizon extraction")
    a.add_argument("storage", type=Path, help="Fresh scratch or a resumable run")
    args = a.parse_args()
    run(args.scratch, args.storage)
