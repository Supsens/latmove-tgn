"""Stream the public archives into private, bounded working sets for the continuous replay.

A complete pass checks each publisher file against the hash in the previously archived
manifest. The working directory is separate from the paper and portable evidence.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import time
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

os.environ.setdefault("POLARS_MAX_THREADS", "3")
import polars as pl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOINT = HERE.parent / "atlas_joint" / "results"
PACKAGE = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
DAY = 86400
WINDOW = DAY // 4
END = 30 * DAY
BOUNDARIES = [14 * DAY, 21 * DAY, END]
SPLITS = ("train", "validation", "test")
TIMELINES = tuple(range(END // WINDOW))
V3 = json.loads((JOINT / "receipt.json").read_bytes())
PINS = {
    "auth.txt.gz": "eee54f2ee202756f25e403b7b896ec1d4c6152f1ab65fc1b5beb3a3187faf53d",
    "redteam.txt.gz": "e8ffba5383035389b0de67ccbe8ec61ba10d3cb4467e754cb9f5188b3d7a4aff",
    "flows.txt.gz": "63998b3abfe7e411aa92c0e903b5b7dbb8aafe882874041f9111fe53e3ff98d5",
}
SEED = 20261106
NAMES = {
    "auth": ["tick", "user", "unused", "src", "dst", "auth", "logon", "orientation", "result"],
    "flows": ["tick", "duration", "src", "sport", "dst", "dport", "protocol", "packets", "bytes"],
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def save(path, obj):
    path = Path(path)
    temp = path.with_suffix(".writing")
    temp.write_bytes((json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    temp.replace(path)


def sampled():
    with ZipFile(PACKAGE) as z:
        manifest = json.loads(z.read("dataset/manifest.json"))
        require(
            {**manifest["source_hashes"], "flows.txt.gz": manifest["flow_source_sha256"]} == PINS,
            "Inconsistent versioned source pins",
        )
        require(manifest["protocol"]["sample_seed"] == SEED, "Unexpected sampling protocol")
        frames = []
        for part, stop in zip(SPLITS, BOUNDARIES, strict=True):
            buf = z.read("dataset/" + part + ".parquet")
            require(hashlib.sha256(buf).hexdigest() == V3["partitions"][part], part)
            f = pl.read_parquet(
                io.BytesIO(buf),
                columns=[
                    "event_id",
                    "timestamp",
                    "source_host",
                    "destination_host",
                    "authentication_type",
                    "logon_type",
                    "success",
                    "label",
                    *V3["flow"],
                ],
            )
            require(f["timestamp"].max() < stop and f["event_id"].is_sorted(), "Time/ordinal")
            frames.append(f)
        f = pl.concat(frames)
    require(len(f) == f["event_id"].n_unique() == 450700, "Sample size")
    require(f["event_id"].is_sorted() and f["timestamp"].is_sorted(), "Sample chronology")
    return f, manifest


def blocks(path, block_bytes=32 << 20):
    with gzip.open(path, "rb") as f:
        while data := f.read(block_bytes):
            if not data.endswith(b"\n"):
                data += f.readline()
            yield data


def parse(block, kind, audit=None):
    schema = dict.fromkeys(NAMES[kind], pl.String)
    frame = pl.read_csv(io.BytesIO(block), has_header=False, schema=schema, quote_char=None)
    if kind == "auth":
        frame = frame.with_columns(
            pl.col("orientation", "result").str.strip_chars(),
            pl.col("tick").str.strip_chars().cast(pl.UInt32),
        )
    else:
        # Apply the archived v3 validity predicates before computing completions.
        # Integer protocol encodings such as 06 and 6 must agree.
        before = len(frame)
        frame = (
            frame.with_columns(
                pl.col("tick", "duration", "packets", "bytes")
                .str.strip_chars()
                .cast(pl.Int64, strict=False),
                pl.col("protocol").str.strip_chars().cast(pl.Int32, strict=False),
            )
            .filter(
                pl.col("tick") >= 0,
                pl.col("duration") >= 0,
                pl.col("packets") >= 0,
                pl.col("bytes") >= 0,
                pl.col("protocol").is_not_null(),
                pl.col("src").is_not_null(),
                pl.col("dst").is_not_null(),
            )
            .with_columns(
                pl.col("tick").cast(pl.UInt32),
                pl.col("duration", "bytes").cast(pl.UInt64),
            )
        )
        if audit is not None:
            audit["scanned"] += before
            audit["invalid"] += before - len(frame)
    require(frame["tick"].is_sorted() and not frame["tick"].null_count(), "Order or time")
    return frame


def categories(name):
    # Index zero is out of vocabulary, including truncated category strings new after fitting.
    lookup = {key: i + 1 for i, key in enumerate(V3[name])}
    return (
        pl.col(name)
        .str.strip_chars()
        .str.to_lowercase()
        .replace_strict(lookup, default=0, return_dtype=pl.UInt8)
    )


def logons(frame, ordinal, keys, matches):
    f = frame.filter(pl.col("orientation") == "LogOn").with_row_index("id", offset=ordinal)
    require(
        not f["result"].null_count() and f["result"].is_in(["Success", "Fail", "Failure"]).all(),
        "Unknown outcome",
    )
    selected = f.filter(pl.col("tick").is_in(keys)).select("id", "tick", "user", "src", "dst")
    for i, t, user, src, dst in selected.iter_rows():
        key = (t, user.strip(), src.strip(), dst.strip())
        if key in matches:
            matches[key].append(i)
    return f.select(
        "id",
        "tick",
        pl.col("src", "dst").str.strip_chars(),
        categories("auth"),
        categories("logon"),
        (pl.col("result") != "Success").cast(pl.UInt8).alias("fail"),
    )


def completions(frame):
    return (
        frame.select(
            "tick",
            pl.col("src", "dst"),
            (pl.col("tick").cast(pl.UInt64) + pl.col("duration")).alias("end"),
            (pl.col("protocol") == 6).cast(pl.UInt8).alias("tcp"),
            (pl.col("protocol") == 17).cast(pl.UInt8).alias("udp"),
            "bytes",
        )
        .filter(pl.col("end") < END)
        .with_columns(pl.col("end").cast(pl.UInt32))
    )


def reviewed_keys(path):
    require(sha(path) == PINS["redteam.txt.gz"], "Changed annotation file")
    with gzip.open(path, "rt", encoding="utf8", newline="") as f:
        rows = [(int(t), u.strip(), s.strip(), d.strip()) for t, u, s, d in csv.reader(f)]
    require(
        len(rows) == 749 and len(set(rows)) == 715 and max(r[0] for r in rows) < END,
        "Changed annotation inventory",
    )
    return {k: [] for k in set(rows)}


def check_tags(matches):
    unique = sorted(v[0] for v in matches.values() if len(v) == 1)
    ambiguous = sorted(i for v in matches.values() if len(v) > 1 for i in v)
    missing = sum(not v for v in matches.values())
    require((len(unique), len(ambiguous), missing) == (700, 2, 14), "Annotation mapping")
    sample, _ = sampled()
    known = sample.filter(pl.col("label") == 1)["event_id"].to_list()
    require(unique == known, "One-to-one LogOn identities differ from prepared sample")
    require(not set(ambiguous).intersection(sample["event_id"]), "Unexpected ambiguous target")
    return dict(unambiguous_ids=unique, ambiguous_ids=ambiguous, unmapped_keys=missing)


def extract(path, root, kind, pilot=0):
    """Use --pilot N for an explicitly non-evidentiary first-N-block engineering check."""
    start = time.perf_counter()
    if not pilot:
        require(sha(path) == PINS[kind + ".txt.gz"], f"Wrong archive digest: {kind}")
    if kind == "auth":
        matches = reviewed_keys(path.parent / "redteam.txt.gz")
        times = sorted({k[0] for k in matches})
    out = root / kind
    require(not out.exists(), "Choose a fresh working directory for " + kind)
    out.mkdir(parents=True)
    ordinal = 0
    last = -1
    pieces = defaultdict(list)
    seen = set()
    bracketed = False
    counts = [0] * 30
    starts = [0] * 30
    audit = dict(scanned=0, invalid=0)
    for j, block in enumerate(blocks(path)):
        raw = parse(block, kind, audit)
        if raw.is_empty():
            continue
        require(raw["tick"][0] >= last, "File chronology")
        last = raw["tick"][-1]
        if last >= END:
            raw = raw.filter(pl.col("tick") < END)
            bracketed = True
        if kind == "auth":
            f = logons(raw, ordinal, times, matches)
            timekey = "tick"
        else:
            for d, n in raw.group_by((pl.col("tick") // DAY).alias("day")).len().iter_rows():
                starts[d] += n
            f = completions(raw)
            timekey = "end"
        ordinal += len(f)
        require(not any(f.null_count().row(0)), "Null field")
        for name in ("src", "dst"):
            seen.update(f[name].unique().to_list())
        for (window,), part in (
            f.with_columns((pl.col(timekey) // WINDOW).alias("window"))
            .partition_by("window", include_key=False, as_dict=True)
            .items()
        ):
            counts[window // 4] += len(part)
            target = out / f"{window:03d}-{j:05d}.parquet"
            part.write_parquet(target, compression="zstd", compression_level=2)
            pieces[window].append([target.name, len(part), sha(target)])
        if not j % 100:
            print(kind, j, ordinal, last, round(time.perf_counter() - start, 1), flush=True)
        if bracketed or (pilot and j + 1 == pilot):
            break
    # No flows may end during a particular window. Keep it empty in the replay.
    require(pilot or bracketed, "Insufficient input horizon")
    if kind == "auth":
        require(pilot or set(pieces) == set(TIMELINES), "Missing sign-in window")
    else:
        require(set(pieces).issubset(TIMELINES), "Invalid flow window")
    info = dict(
        file=kind + ".txt.gz",
        sha256=None if pilot else PINS[kind + ".txt.gz"],
        pilot=pilot,
        hosts=sorted(seen),
        pieces=pieces,
        rows=ordinal,
        counts=counts,
    )
    if kind == "auth" and not pilot:
        info.update(check_tags(matches))
        _, manifest = sampled()
        grouped = [sum(counts[:14]), sum(counts[14:21]), sum(counts[21:])]
        require(grouped == [manifest["population_counts"][k] for k in SPLITS], "Population counts")
    if kind == "flows":
        info.update(starts=starts, parsedThroughFinalBlock=audit)
    save(out / "inventory.json", info)
    print(
        kind, "rows", ordinal, "hosts", len(seen), "seconds", round(time.perf_counter() - start, 2)
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("kind", choices=["auth", "flows"])
    a.add_argument("input", type=Path)
    a.add_argument("scratch", type=Path)
    a.add_argument("--pilot", type=int, default=0)
    args = a.parse_args()
    extract(args.input, args.scratch, args.kind, args.pilot)
