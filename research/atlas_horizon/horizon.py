"""Bounded, authentication-only extraction and strict-second iteration over the LANL release."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import time
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

for key in ("POLARS_MAX_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[key] = "2"

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PACKAGE = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
DAY = 86400
FIT = 115200
TEST = 147600
TAIL = 30 * DAY
CUTS = (FIT, TEST, TAIL)
WINDOWS = ("fit", "calibration", "early", "tail")
AUTH = "eee54f2ee202756f25e403b7b896ec1d4c6152f1ab65fc1b5beb3a3187faf53d"
ANNOTATIONS = "e8ffba5383035389b0de67ccbe8ec61ba10d3cb4467e754cb9f5188b3d7a4aff"
JOINT = "6ca8fc9747879c310fe77b095b654a13db372b3950776b5819738329068c5b29"
PLAN = "26eaf7caba5b5efa02bb3d0829c620b27c5fa52938abd3219434bd68562f131e"
RAW = ("tick", "user", "unused", "src", "dst", "auth", "logon", "direction", "result")
FIELDS = {
    "id": pl.UInt32,
    "tick": pl.UInt32,
    "src": pl.UInt32,
    "dst": pl.UInt32,
    "auth": pl.UInt8,
    "logon": pl.UInt8,
    "fail": pl.UInt8,
}
COUNT_FIELDS = ("rows", "remote", "failures", "auth_oov", "logon_oov")
BLOCK_SIZE = 32 << 20


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(path):
    with Path(path).open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def save(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    with path.open("xb") as f:
        f.write(raw)


def blocks(path, pilot):
    with gzip.open(path, "rb") as f:
        i = 0
        while not pilot or i < pilot:
            block = f.read(BLOCK_SIZE)
            if not block:
                break
            if not block.endswith(b"\n"):
                block += f.readline()
            yield block
            i += 1


def parsed(block):
    """Select every LogOn in original order. The raw account survives only for the audit."""
    df = pl.read_csv(
        io.BytesIO(block),
        schema=dict.fromkeys(RAW, pl.String),
        has_header=False,
        empty_string_is_null=False,
    )
    df = df.with_columns(pl.col("tick").str.strip_chars().cast(pl.UInt32))
    require(not df["tick"].null_count() and df["tick"].is_sorted(), "Unordered timestamps")
    f = df.filter(pl.col("direction").str.strip_chars() == "LogOn").select(
        "tick",
        "user",
        pl.col("src", "dst", "result").str.strip_chars(),
        pl.col("auth", "logon").str.strip_chars().str.to_lowercase(),
    )
    require(f["result"].is_in(["Success", "Fail", "Failure"]).all(), "Unrecognized LogOn result")
    f = f.with_columns((pl.col("result") != "Success").cast(pl.UInt8).alias("fail")).drop("result")
    require(not any(f.null_count().row(0)), "Null input")
    return f, len(df), df["tick"][0], df["tick"][-1]


def vocabulary(path, pilot):
    cats = {"auth": set(), "logon": set()}
    complete = False
    for block in blocks(path, pilot):
        f, _, _, last = parsed(block)
        prefix = f.filter(pl.col("tick") < FIT)
        for col in cats:
            cats[col].update(prefix[col].unique().to_list())
        if last >= FIT:
            complete = True
            break
    require(pilot or complete, "Input stops before vocabulary cutoff")
    require(all(0 < len(v) < 256 for v in cats.values()), "Category count outside UInt8 range")
    return {k: sorted(v) for k, v in cats.items()}, complete


class Encoder:
    """Allocate endpoint codes at their first occurrence, resolving row ties source first."""

    def __init__(self, cats):
        self.names = []
        self.lookup = {}
        self.cats = {k: pl.Enum(values) for k, values in cats.items()}

    def transform(self, frame):
        require(tuple(frame.columns) == tuple(FIELDS), "Unexpected field reached feature encoder")
        found = set(frame["src"].unique().to_list()) | set(frame["dst"].unique().to_list())
        require("" not in found and None not in found, "Missing endpoint")
        unseen = found - self.lookup.keys()
        if unseen:
            # Use first incidence in the stream, independent of decompression boundaries.
            first = (
                pl.concat(
                    [
                        frame.select(
                            pl.col(name).alias("host"),
                            (pl.col("id").cast(pl.UInt64) * 2 + side).alias("position"),
                        ).filter(pl.col("host").is_in(list(unseen)))
                        for side, name in enumerate(("src", "dst"))
                    ]
                )
                .group_by("host")
                .agg(pl.col("position").min())
                .sort("position")
            )
            for host in first["host"].to_list():
                self.lookup[host] = len(self.names)
                self.names.append(host)
            require(len(self.names) <= 65536, "Host code overflow")
            self.host_type = pl.Enum(self.names)
        result = frame.select(
            "id",
            "tick",
            pl.col("src", "dst").cast(self.host_type).to_physical().cast(pl.UInt32),
            *(
                pl.col(k)
                .cast(typ, strict=False)
                .to_physical()
                .cast(pl.UInt8)
                .add(1)
                .fill_null(0)
                .alias(k)
                for k, typ in self.cats.items()
            ),
            "fail",
        )
        require(
            dict(result.schema) == FIELDS and not any(result.null_count().row(0)), "Feature schema"
        )
        return result


class Audit:
    """Annotation matching is a side calculation and cannot select model observations."""

    def __init__(self, path):
        require(sha(path) == ANNOTATIONS, "Incorrect annotation archive")
        with gzip.open(path, "rt", encoding="utf8", newline="") as f:
            keys = [(int(t), user.strip(), s.strip(), d.strip()) for t, user, s, d in csv.reader(f)]
        self.matches = {key: [] for key in keys}
        self.published = len(keys)
        self.times = sorted({k[0] for k in keys})
        require(
            len(keys) == 749 and len(self.matches) == 715 and self.times[-1] < TAIL,
            "Annotation inventory",
        )

    def observe(self, frame):
        if frame["tick"][-1] < self.times[0] or frame["tick"][0] > self.times[-1]:
            return
        selected = frame.filter(pl.col("tick").is_in(self.times)).select(
            "tick", "user", "src", "dst", "id"
        )
        for t, u, s, d, i in selected.iter_rows():
            key = t, u.strip(), s, d
            if key in self.matches:
                self.matches[key].append(i)

    def finish(self, encoder, pilot):
        tags = []
        ambiguous = []
        for (t, _, s, d), ids in self.matches.items():
            if len(ids) == 1:
                tags.append(dict(id=ids[0], tick=t, src=encoder.lookup[s], dst=encoder.lookup[d]))
            elif ids:
                ambiguous.extend(ids)
        tags.sort(key=lambda row: row["id"])
        missing = sum(not ids for ids in self.matches.values())
        if not pilot:
            require(
                (len(tags), len(ambiguous), missing) == (700, 2, 14), "Annotation reconciliation"
            )
        return dict(
            tags=tags,
            annotations=dict(
                published=self.published,
                keys=len(self.matches),
                matched=len(tags),
                missing=missing,
                ambiguous_keys=sum(len(v) > 1 for v in self.matches.values()),
                ambiguous_rows=len(ambiguous),
            ),
            unambiguous_ids=[r["id"] for r in tags],
            ambiguous_ids=sorted(ambiguous),
            unmapped_keys=missing,
        )


class Reference:
    """Match the v3 prepared observations without using any of them as model input."""

    def __init__(self):
        receipt = HERE.parent / "atlas_joint" / "results" / "receipt.json"
        require(sha(receipt) == JOINT, "Prepared partition hashes")
        expected = json.loads(receipt.read_bytes())["partitions"]
        pieces = []
        with ZipFile(PACKAGE) as package:
            for split in ("train", "validation", "test"):
                data = package.read("dataset/" + split + ".parquet")
                require(hashlib.sha256(data).hexdigest() == expected[split], "Prepared partition")
                pieces.append(
                    pl.read_parquet(
                        io.BytesIO(data),
                        columns=[
                            "event_id",
                            "timestamp",
                            "source_host",
                            "destination_host",
                            "authentication_type",
                            "logon_type",
                            "success",
                            "label",
                        ],
                    )
                )
        f = pl.concat(pieces)
        self.ids = f["event_id"].to_numpy()
        require(len(f) == 450700 and np.all(self.ids[1:] > self.ids[:-1]), "Reference ordinals")
        self.tagged = f.filter(pl.col("label") == 1)["event_id"].to_list()
        self.frame = f.select(
            pl.col("event_id").cast(pl.UInt32).alias("id"),
            pl.col("timestamp").cast(pl.UInt32).alias("tick"),
            pl.col("source_host").str.strip_chars().alias("src"),
            pl.col("destination_host").str.strip_chars().alias("dst"),
            pl.col("authentication_type").str.strip_chars().str.to_lowercase().alias("auth"),
            pl.col("logon_type").str.strip_chars().str.to_lowercase().alias("logon"),
            (~pl.col("success").cast(pl.Boolean)).cast(pl.UInt8).alias("fail"),
        )
        self.cursor = 0

    def observe(self, frame):
        if self.cursor == len(self.ids):
            return
        end = int(np.searchsorted(self.ids, frame["id"][-1], side="right"))
        if end > self.cursor:
            start = self.cursor
            active = (self.ids[start:end] - frame["id"][0]).astype(np.uint32)
            require(
                frame[active].equals(self.frame.slice(start, end - start)), "Prepared rows differ"
            )
            self.cursor = end

    def finish(self, labels, full):
        if full:
            require(
                self.cursor == 450700 and labels["unambiguous_ids"] == self.tagged, "Prepared tags"
            )
            require(
                not set(labels["ambiguous_ids"]).intersection(self.ids.tolist()), "Ambiguous key"
            )
        return self.cursor


def segments(f):
    tick = f["tick"].to_numpy()
    start = 0
    while start < len(f):
        t = int(tick[start])
        day = t // DAY
        index = bisect_right(CUTS, t)
        boundary = (day + 1) * DAY
        if index < len(CUTS):
            boundary = min(boundary, CUTS[index])
        stop = int(np.searchsorted(tick, boundary))
        yield day, WINDOWS[index], f.slice(start, stop - start)
        start = stop


def count(part):
    return dict(
        first_id=part["id"][0],
        first_tick=part["tick"][0],
        last_tick=part["tick"][-1],
        rows=len(part),
        remote=int((part["src"] != part["dst"]).sum()),
        failures=int(part["fail"].sum()),
        auth_oov=int((part["auth"] == 0).sum()),
        logon_oov=int((part["logon"] == 0).sum()),
    )


def aggregate(pieces, tags):
    total = {k: sum(p[k] for p in pieces) for k in COUNT_FIELDS}
    first = pieces[0] if pieces else {}
    last = pieces[-1] if pieces else {}
    start = first.get("first_id")
    n = sum(start is not None and start <= r["id"] < start + total["rows"] for r in tags)
    return dict(
        **total,
        first_id=start,
        first_tick=first.get("first_tick"),
        last_tick=last.get("last_tick"),
        tags=n,
    )


class Coverage:
    """Feature-independent source counts for later aggregate diagnostics."""

    def __init__(self):
        self.hist = {w: np.zeros((2, 65536), dtype=np.int64) for w in WINDOWS}

    def observe(self, part, window):
        s, d = part["src"].to_numpy(), part["dst"].to_numpy()
        self.hist[window][0] += np.bincount(s, minlength=65536)
        self.hist[window][1] += np.bincount(s[s != d], minlength=65536)

    def report(self, tags):
        sources = sorted({t["src"] for t in tags})
        return {
            w: dict(
                sources=int(np.count_nonzero(counts[0])),
                remote_sources=int(np.count_nonzero(counts[1])),
                tag_sources=[
                    dict(src=s, rows=int(counts[0, s]), remote=int(counts[1, s])) for s in sources
                ],
            )
            for w, counts in self.hist.items()
        }

    def frequencies(self):
        # Suppress individual source keys. Retain only within-window multiplicities.
        return {
            w: [
                [n, r, h]
                for (n, r), h in sorted(Counter((int(n), int(r)) for n, r in counts.T if n).items())
            ]
            for w, counts in self.hist.items()
        }


def extract(path, scratch, annotations=None, pilot=0):
    start = time.perf_counter()
    require(sha(HERE / "design.json") == PLAN, "Extraction specification changed")
    spec = json.loads((HERE / "design.json").read_bytes())
    require(
        [spec[k] for k in ("auth", "redteam", "reference")] == [AUTH, ANNOTATIONS, JOINT],
        "Source pins",
    )
    require(sha(ROOT / "src/latmove_tgn/data/lanl_parser.py") == spec["parser"], "Parser pin")
    require(not scratch.exists(), "Choose a fresh private scratch path")
    require(pilot >= 0, "Pilot block count")
    if not pilot:
        require(sha(path) == AUTH, "Incorrect authentication archive")
    audit = Audit(annotations or path.parent / "redteam.txt.gz")
    reference = Reference()
    cats, complete = vocabulary(path, pilot)
    encoder = Encoder(cats)
    coverage = Coverage()
    scratch.mkdir(parents=True)
    pieces = []
    rows = raw = decoded = 0
    last = -1
    for j, block in enumerate(blocks(path, pilot)):
        f, n, first, final = parsed(block)
        decoded += len(block)
        raw += n
        require(first >= last, "Timestamp reversal between blocks")
        last = final
        if not len(f):
            continue
        f = f.with_row_index("id", offset=rows)
        audit.observe(f)
        features = f.select(list(FIELDS))
        reference.observe(features)
        coded = encoder.transform(features)
        rows += len(coded)
        for day, window, part in segments(coded):
            stats = count(part)
            coverage.observe(part, window)
            file = scratch / f"events-{len(pieces):05d}.parquet"
            part.drop("id").write_parquet(
                file, compression="zstd", compression_level=2, row_group_size=65536
            )
            pieces.append(
                dict(
                    day=day,
                    window=window,
                    file=file.name,
                    sha256=sha(file),
                    bytes=file.stat().st_size,
                    **stats,
                )
            )
        if j % 100 == 0:
            print(
                "block",
                j,
                "logons",
                rows,
                "through",
                last,
                "seconds",
                round(time.perf_counter() - start, 2),
                flush=True,
            )
    require(pieces and (pilot or pieces[-1]["last_tick"] >= 57 * DAY), "Incomplete horizon")
    labels = audit.finish(encoder, pilot)
    checked = reference.finish(labels, not pilot)
    tags = labels["tags"]
    days = [
        dict(day=d, **aggregate([p for p in pieces if p["day"] == d], tags))
        for d in range(pieces[-1]["day"] + 1)
    ]
    windows = {w: aggregate([p for p in pieces if p["window"] == w], tags) for w in WINDOWS}
    counts = [d["rows"] for d in days]
    if not pilot:
        require(
            [sum(counts[i:j]) for i, j in [(0, 14), (14, 21), (21, 30)]]
            == [101469323, 47686891, 66599593],
            "First 30 days",
        )
    require(not windows["fit"]["auth_oov"] and not windows["fit"]["logon_oov"], "Training OOV")
    save(scratch / "names.json", encoder.names)
    raw_histogram = json.dumps(
        coverage.frequencies(), sort_keys=True, separators=(",", ":")
    ).encode()
    histogram = scratch / "frequencies.json.gz"
    with histogram.open("xb") as fh:
        fh.write(gzip.compress(raw_histogram, mtime=0))
    info = dict(
        protocol=PLAN,
        extractor_sha256=sha(Path(__file__)),
        pilot=pilot,
        sha256=None if pilot else AUTH,
        redteam_sha256=ANNOTATIONS,
        vocab_complete=complete,
        rows=rows,
        raw_rows=raw,
        raw_bytes=decoded,
        first_tick=pieces[0]["first_tick"],
        last_tick=pieces[-1]["last_tick"],
        last_raw_tick=last,
        hosts=len(encoder.names),
        names_sha256=sha(scratch / "names.json"),
        frequencies_sha256=sha(histogram),
        reference_checked=checked,
        counts=counts,
        remote=[d["remote"] for d in days],
        days=days,
        windows=windows,
        coverage=coverage.report(tags),
        pieces=pieces,
        **cats,
        **labels,
    )
    save(scratch / "inventory.json", info)
    save(scratch / "commit.json", dict(inventory_sha256=sha(scratch / "inventory.json")))
    print(
        "rows",
        rows,
        "hosts",
        info["hosts"],
        "elapsed",
        round(time.perf_counter() - start, 2),
        "bytes",
        sum(p["bytes"] for p in pieces),
        flush=True,
    )
    return info


class Stream:
    """Read one day at a time, in arrival order, with no split seconds."""

    def __init__(self, scratch):
        self.root = Path(scratch)
        receipt = json.loads((self.root / "commit.json").read_bytes())
        inventory = self.root / "inventory.json"
        require(sha(inventory) == receipt["inventory_sha256"], "Inventory digest")
        self.info = json.loads(inventory.read_bytes())
        index = self.root / "names.json"
        require(sha(index) == self.info["names_sha256"], "Host map digest")
        self.names = json.loads(index.read_bytes())
        require(
            len(self.names) == len(set(self.names)) == self.info["hosts"] <= 65536,
            "Host dictionary",
        )
        self.by_day = defaultdict(list)
        cursor = 0
        previous = -1
        for i, p in enumerate(self.info["pieces"]):
            require(
                p["file"] == f"events-{i:05d}.parquet"
                and p["first_id"] == cursor
                and previous <= p["first_tick"] <= p["last_tick"]
                and p["first_tick"] // DAY == p["day"] == p["last_tick"] // DAY,
                "Piece metadata",
            )
            self.by_day[p["day"]].append(p)
            cursor += p["rows"]
            previous = p["last_tick"]
        require(cursor == self.info["rows"] and previous == self.info["last_tick"], "Stream size")

    def read(self, p):
        path = self.root / p["file"]
        require(sha(path) == p["sha256"], "Feature piece digest")
        f = pl.read_parquet(path).with_row_index("id", offset=p["first_id"])
        require(
            dict(f.schema) == FIELDS
            and len(f) == p["rows"]
            and f["tick"].is_sorted()
            and f["tick"][0] == p["first_tick"]
            and f["tick"][-1] == p["last_tick"],
            "Feature piece",
        )
        return f

    def chunks(self, day, limit=65536):
        require(type(limit) is int and limit > 0, "Positive integer limit expected")
        require(0 <= day < len(self.info["days"]), "Day outside extracted range")
        remainder = None
        for part in self.by_day[day]:
            frame = self.read(part)
            if remainder is not None:
                frame = pl.concat([remainder, frame], rechunk=True)
            tick = frame["tick"].to_numpy()
            start = 0
            while start + limit < len(frame):
                end = start + limit
                if tick[end - 1] == tick[end]:
                    left = int(np.searchsorted(tick, tick[end]))
                    end = (
                        left
                        if left > start
                        else int(np.searchsorted(tick, tick[end], side="right"))
                    )
                if end == len(frame):
                    break
                yield frame.slice(start, end - start)
                start = end
            remainder = frame.slice(start)
        if remainder is not None and len(remainder):
            yield remainder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--pilot", type=int, default=0)
    parser.add_argument(
        "--out", type=Path, help="Optional public inventory for a complete extraction"
    )
    args = parser.parse_args()
    require(not (args.out and args.pilot), "Pilot runs cannot produce public evidence")
    if args.out:
        require(not args.out.exists(), "Choose a fresh evidence destination")
    extract(args.input, args.scratch, args.annotations, args.pilot)
    if args.out:
        from publish import publish

        publish(args.scratch, args.out)
