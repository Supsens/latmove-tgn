"""Build, fit and evaluate the fixed continuous protocol with bounded working memory."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
from census import DAY, HERE, PINS, TIMELINES, V3, require, sampled, save, sha
from detectors import (
    AMBIGUOUS,
    CURRENT,
    NAMES,
    REMOTE,
    SAMPLE,
    SOURCE,
    TAG,
    Panel,
    Prepared,
    configure,
    torch,
    xgb,
)
from history import AUTH, LOGON, Carry, Reader, vectorize

FIELDS = ["id", "tick", "src", "dst", "auth", "logon", "fail"]
NTLM = 1 + V3["auth"].index("ntlm")
NETWORK = 1 + V3["logon"].index("network")


def observed_masks(f, src_hosts, ambiguous):
    src = f["src"].to_numpy()
    dst = f["dst"].to_numpy()
    # Both diagnostics are binary controls derived from training-tag regularities.
    remote = src != dst
    signature = (
        remote
        & (f["auth"].to_numpy() == NTLM)
        & (f["logon"].to_numpy() == NETWORK)
        & (f["fail"].to_numpy() == 0)
    )
    out = remote.astype(np.uint8) * REMOTE
    out[np.isin(src, src_hosts)] |= SOURCE
    out[signature] |= CURRENT
    out[np.isin(f["id"].to_numpy(), ambiguous)] |= AMBIGUOUS
    return out


class Study:
    def __init__(self, reader, pilot=False):
        self.reader = reader
        self.pilot = pilot
        cfg = reader.info["auth"]
        self.am = np.array(cfg.get("ambiguous_ids", []), dtype=np.uint32)
        f, self.manifest = sampled()
        train_tags = f.filter((pl.col("timestamp") < 14 * DAY) & (pl.col("label") == 1))
        names = set(train_tags["source_host"].to_list())
        self.sources = [i for i, host in enumerate(reader.names) if host in names]
        if pilot:
            f = f.filter(pl.col("event_id") < cfg["rows"])
        else:
            require(len(self.sources) == 4, "Training source rule")
            require(
                all(v["sha256"] == PINS[v["file"]] for v in reader.info.values()),
                "Publisher inputs",
            )
        self.reference = reader.normalize(f)
        self.ids = self.reference["id"].to_numpy()
        self.labels = self.reference["label"].to_numpy()
        self.flow = self.reference.select(V3["flow"]).to_numpy()
        self.fields = self.reference.select(FIELDS).to_numpy()
        examples = json.loads((HERE.parent / "atlas_joint" / "joint.json").read_bytes())
        self.example_ids = np.sort([int(c["id"]) for c in examples["cases"]])
        self.carry = Carry()
        self.cursor = 0
        self.matched = 0
        self.coverage = []
        self.models = None

    def day(self, d):
        stats = dict(
            day=d,
            rows=0,
            sampled=0,
            tags=0,
            remote=0,
            direct=0,
            directTags=0,
            pastOnly=0,
            pastOnlyTags=0,
            ambiguous=0,
            source=0,
            current=0,
            flowStarts=self.reader.info["flows"]["starts"][d],
            flowEnds=self.reader.info["flows"]["counts"][d],
        )
        for window in range(4 * d, 4 * d + 4):
            if window not in TIMELINES:
                raise ValueError("Window")
            lookup = self.reader.window(window)
            for f in self.reader.chunks(window):
                ids = f["id"].to_numpy()
                require(
                    np.array_equal(ids, np.arange(self.cursor, self.cursor + len(f))), "Ordinal gap"
                )
                self.cursor += len(f)
                src = f["src"].to_numpy()
                dst = f["dst"].to_numpy()
                tick = f["tick"].to_numpy()
                require(tick[0] // DAY == d == tick[-1] // DAY, "Crossed boundary")
                values = lookup.lookup(src, dst, tick)
                features = vectorize(f, values)
                enc = self.carry.encode(f, features, values)
                # Match the exact original targets after encoding. Flags cannot write to memory.
                lo, hi = np.searchsorted(self.ids, [int(ids[0]), int(ids[-1]) + 1])
                require(lo == self.matched, "Discontinuous target ledger")
                self.matched = hi
                take = self.ids[lo:hi] - ids[0]
                if hi > lo:
                    require(
                        np.array_equal(self.fields[lo:hi], f[take].select(FIELDS).to_numpy()),
                        f"Different encoded observation at {int(ids[0])}",
                    )
                    np.testing.assert_array_equal(self.flow[lo:hi], values[take])
                flags = observed_masks(f, self.sources, self.am)
                flags[take] |= SAMPLE
                tagged = take[self.labels[lo:hi] == 1]
                flags[tagged] |= TAG
                direct = values[:, 0] > 0
                prior = ((enc.index >= 0) & (enc.current[enc.index, -4] > 0)).any(axis=(1, 2))
                earlier = prior & ~direct
                for key, count in [
                    ("rows", len(f)),
                    ("sampled", len(take)),
                    ("tags", len(tagged)),
                    ("remote", (src != dst).sum()),
                    ("direct", direct.sum()),
                    ("directTags", direct[tagged].sum()),
                    ("pastOnly", earlier.sum()),
                    ("pastOnlyTags", earlier[tagged].sum()),
                    ("ambiguous", np.count_nonzero(flags & AMBIGUOUS)),
                    ("source", np.count_nonzero(flags & SOURCE)),
                    ("current", np.count_nonzero(flags & CURRENT)),
                ]:
                    stats[key] += int(count)
                yield enc, take, flags
            del lookup
        require(self.reader.info["auth"]["counts"][d] == stats["rows"], "Day count")
        self.coverage.append(stats)

    def checkpoint(self, cache, d):
        out = cache / f"state{d:02d}"
        out.mkdir(exist_ok=True)
        np.savez_compressed(out / "context.npz", **vars(self.carry))
        self.reader.past.write_parquet(out / "completions.parquet")
        summary = dict(
            cursor=int(self.cursor),
            matched=int(self.matched),
            coverage=self.coverage,
            models=self.models,
            context=sha(out / "context.npz"),
            flow=sha(out / "completions.parquet"),
        )
        save(out / "state.json", summary)

    def resume(self, cache, d):
        path = cache / f"state{d:02d}"
        info = json.loads((path / "state.json").read_bytes())
        require(
            sha(path / "context.npz") == info["context"]
            and sha(path / "completions.parquet") == info["flow"],
            "Modified state",
        )
        self.reader.past = pl.read_parquet(path / "completions.parquet")
        self.reader.next_window = (d + 1) * 4
        with np.load(path / "context.npz", allow_pickle=False) as data:
            for k in vars(self.carry):
                setattr(self.carry, k, data[k] if k != "last" else int(data[k]))
        self.models = info["models"]
        self.cursor = info["cursor"]
        self.matched = info["matched"]
        self.coverage = info["coverage"]
        require(
            len(self.coverage) == d + 1 and self.cursor == sum(s["rows"] for s in self.coverage),
            "Inconsistent resume time",
        )
        for j in range(14, d + 1):
            for name, digest in self.coverage[j]["hashes"].items():
                require(sha(cache / "scores" / name) == digest, "Stored prediction digest")

    def capture(self, observations, enc, scores):
        """After scoring, extract the original lab's fixed IDs and passive neighbors."""
        a, b = np.searchsorted(
            self.example_ids, [enc.event[0], int(enc.event[len(scores) - 1]) + 1]
        )

        def record(i):
            x = enc.current[i]
            identity = str(int(enc.event[i]))
            if identity not in observations["events"]:
                auth = int(np.argmax(x[:AUTH]))
                logon = int(np.argmax(x[AUTH : AUTH + LOGON]))
                src, dst, n, size, tcp, udp = enc.meta[i]
                observations["events"][identity] = dict(
                    id=identity,
                    time=int(enc.time[i]),
                    source=self.reader.names[int(src)],
                    destination=self.reader.names[int(dst)],
                    auth=(["<other>", *V3["auth"]])[auth],
                    logon=(["<other>", *V3["logon"]])[logon],
                    success=not bool(x[-6]),
                    count=int(n),
                    bytes=int(size),
                    tcp=float(tcp),
                    udp=float(udp),
                )
            return identity

        for ordinal in self.example_ids[a:b]:
            i = int(ordinal) - int(enc.event[0])
            key = record(i)
            require(key == str(ordinal), "Mismatched lab event")
            prior = [
                [dict(id=record(j), role=int(r)) for j, r in zip(ids, roles, strict=True) if j >= 0]
                for ids, roles in zip(enc.index[i], enc.role[i], strict=True)
            ]
            observations["cases"][key] = dict(
                history=prior,
                thin=float(scores[i, NAMES.index("thin-joint-42")]),
                intact=float(scores[i, NAMES.index("intact-joint-42")]),
            )

    def produce(self, cache, panel, d):
        folder = cache / "scores"
        folder.mkdir(exist_ok=True)
        n = self.reader.info["auth"]["counts"][d]
        # Model-major layout permits exact order statistics with one detector in memory.
        out = folder / f"scores{d:02d}.f32"
        meta = folder / f"flags{d:02d}.u8"
        mapped = np.memmap(out, mode="w+", shape=(len(NAMES), n), dtype="<f4")
        cursor = 0
        lab = folder / f"events{d:02d}.json"
        observations = dict(events={}, cases={})
        with meta.open("wb") as file:
            for enc, _, flags in self.day(d):
                scores = panel.predict(enc, flags)
                self.capture(observations, enc, scores)
                flags.tofile(file)
                mapped[:, cursor : cursor + len(flags)] = scores.T
                cursor += len(flags)
        require(cursor == n, "Truncated output")
        mapped.flush()
        del mapped
        save(lab, observations)
        self.coverage[-1]["hashes"] = {p.name: sha(p) for p in [out, meta, lab]}


def run(scratch, pilot=False, first=0):
    start = time.monotonic()
    pins = configure()
    cache = scratch / ("benchmark" if pilot else "evaluation")
    reader = Reader(scratch, pilot)
    study = Study(reader, pilot)
    identity = dict(
        pins=pins,
        files={k: sha(scratch / k / "inventory.json") for k in ("auth", "flows")},
        code={
            p.name: sha(p)
            for p in [
                HERE / name for name in ("census.py", "history.py", "detectors.py", "replay.py")
            ]
        },
        versions=dict(
            torch=str(torch.__version__),
            polars=pl.__version__,
            numpy=np.__version__,
            xgb=xgb.__version__,
        ),
        names=list(NAMES),
        pilot=pilot,
    )
    if not first:
        require(not cache.exists(), "Select a fresh scratch or resume from an existing checkpoint")
        cache.mkdir()
        save(cache / "definition.json", identity)
    else:
        require(14 <= first <= 30 and not pilot, "Restart after fitting, from day 14 to 30")
        require(
            identity == json.loads((cache / "definition.json").read_bytes()),
            "Changed study or inputs",
        )
        study.resume(cache, first - 1)
    if pilot:
        study.produce(cache, Panel(None, None, pilot=True), 0)
        print("Engineering benchmark only", study.coverage, round(time.monotonic() - start, 2))
        return
    if not first:
        prep = Prepared(100598)
        for d in range(14):
            for enc, ids, flags in study.day(d):
                prep.add(enc.gather(ids))
                require(np.all(flags[flags & TAG != 0] & CURRENT), "Development signature changed")
            print(
                "Prepared training day",
                d,
                prep.cursor,
                round(time.monotonic() - start, 1),
                flush=True,
            )
        require(study.matched == 100598, "Training targets")
        (cache / "models").mkdir()
        study.models = prep.train(study.labels[:100598], cache / "models")
        del prep
        study.checkpoint(cache, 13)
        first = 14
    panel = Panel(cache / "models", study.models)
    for d in range(first, 30):
        study.produce(cache, panel, d)
        study.checkpoint(cache, d)
        print(
            "Scored day",
            d,
            study.cursor,
            "targets",
            study.matched,
            "seconds",
            round(time.monotonic() - start, 1),
            flush=True,
        )
    require(study.cursor == 215755807 and study.matched == 450700, "Incomplete cohort")
    save(
        cache / "complete.json",
        dict(
            coverage=study.coverage,
            models=study.models,
            inputs=identity,
            ambiguous=study.am.tolist(),
        ),
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("scratch", type=Path)
    a.add_argument("--pilot", action="store_true")
    a.add_argument("--first", type=int, default=0)
    args = a.parse_args()
    run(args.scratch, args.pilot, args.first)
