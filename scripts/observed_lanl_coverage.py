"""Audit archived LANL tagged terminals against complete within-shift authentication prefixes."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import zipfile
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "artifacts/portable/flow-20261115-v1/dataset/portable-flow-inputs.zip"
TAGS = ROOT / "delivery/continuity-edition/evidence/lanl_tag_coverage.csv"
OUT = ROOT / "delivery/observed-edition/evidence/lanl"
RAW_SHA = "eee54f2ee202756f25e403b7b896ec1d4c6152f1ab65fc1b5beb3a3187faf53d"
RED_SHA = "e8ffba5383035389b0de67ccbe8ec61ba10d3cb4467e754cb9f5188b3d7a4aff"
TEST_SHA = "644cf132276de2179da515ea50f0e4dd4cae530d8cc042c76aec47878ad88132"
TAG_SHA = "cfd86748cf906f62659f6eb7470f995a7ac8fa5c0d8551797423003d12ffccb9"
FIELDS = [
    "event_id",
    "timestamp",
    "source_user",
    "source_host",
    "destination_host",
    "authentication_type",
    "logon_type",
    "success",
]
RAW_COLUMNS = [
    "timestamp",
    "source_user",
    "destination_user",
    "source_host",
    "destination_host",
    "authentication_type",
    "logon_type",
    "orientation",
    "result",
]


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def blocks(handle, size=16 * 1024**2):
    while data := handle.read(size):
        if not data.endswith(b"\n"):
            data += handle.readline()
        yield data


def decoded(data, ordinal):
    frame = pl.read_csv(
        io.BytesIO(data),
        has_header=False,
        new_columns=RAW_COLUMNS,
        schema_overrides=[pl.Int64] + [pl.String] * 8,
    )
    logs = frame.filter(pl.col("orientation") == "LogOn").with_row_index("event_id", offset=ordinal)
    if not logs["result"].is_in(["Success", "Fail", "Failure"]).all():
        raise ValueError("Unknown LogOn result")
    return logs.with_columns(
        pl.col("event_id").cast(pl.Int64), (pl.col("result") == "Success").alias("success")
    ).select(FIELDS)


def extract(raw, intervals, cache):
    """Skip out-of-window blocks after counting LogOn lines to preserve raw ordinals."""
    cache.mkdir(parents=True, exist_ok=True)
    ordinal = 0
    last_time = -1
    after_end = False
    last_needed = max(intervals.values())
    fragments = {start: [] for start in intervals}
    with gzip.open(raw, "rb") as handle:
        for num, data in enumerate(blocks(handle)):
            first = int(data[: data.index(b",")])
            last_start = data.rfind(b"\n", 0, len(data) - 1) + 1
            last = int(data[last_start : data.index(b",", last_start)])
            if first < last_time or last < first:
                raise ValueError("Chronology changed")
            last_time = last
            if first > last_needed:
                after_end = True
                break
            count = data.count(b",LogOn,")
            overlaps = [start for start, end in intervals.items() if first <= end and last >= start]
            if overlaps:
                logs = decoded(data, ordinal)
                if len(logs) != count or not logs["timestamp"].is_sorted():
                    raise ValueError("LogOn count or order mismatch")
                for start in overlaps:
                    part = logs.filter(pl.col("timestamp").is_between(start, intervals[start]))
                    if len(part):
                        path = cache / f"{start}-{num}.parquet"
                        part.write_parquet(path)
                        fragments[start].append(path)
            ordinal += count
    if not (after_end or last_time > last_needed) or not all(fragments.values()):
        raise ValueError("Archive does not bracket the requested intervals")
    return fragments


def reconcile(sample, raw):
    observed = (
        raw.join(sample.select("event_id"), on="event_id", how="semi")
        .select(FIELDS)
        .sort("event_id")
    )
    if not observed.equals(sample.select(FIELDS).sort("event_id")):
        raise ValueError(
            "Sampled authentication fields or original LogOn ordinals do not reconcile"
        )


def predecessors(logs, event):
    before = logs.filter(
        pl.col("success")
        & (pl.col("source_host") != pl.col("destination_host"))
        & (pl.col("destination_host") == event["source_host"])
        & (pl.col("timestamp") < event["timestamp"])
    )
    valid = before.filter(pl.col("source_host") != event["destination_host"])
    return len(before), valid


def audit(raw, redteam, out, cache):
    if sha(raw) != RAW_SHA or sha(redteam) != RED_SHA or sha(TAGS) != TAG_SHA:
        raise ValueError("Source digest mismatch")
    tags = pl.read_csv(TAGS)
    with zipfile.ZipFile(ARCHIVE) as z:
        member = z.read("dataset/test.parquet")
    if hashlib.sha256(member).hexdigest() != TEST_SHA:
        raise ValueError("Portable test partition changed")
    sample = pl.read_parquet(io.BytesIO(member), columns=[*FIELDS, "label"])
    if set(sample.filter(pl.col("label") == 1)["event_id"]) != set(tags["event_id"]):
        raise ValueError("Archived tagged cohort mismatch")
    with gzip.open(redteam, "rt") as handle:
        published = {(int(t), u, s, d) for t, u, s, d in csv.reader(handle)}
    intervals = dict(tags.group_by("shift_start").agg(pl.col("timestamp").max()).iter_rows())
    fragments = extract(raw, intervals, cache)
    results, shifts = [], []
    for start, end in sorted(intervals.items()):
        logs = pl.read_parquet(fragments[start]).sort("event_id")
        prefix = sample.filter(pl.col("timestamp").is_between(start, end))
        reconcile(prefix, logs)
        observed_tags = prefix.filter(pl.col("label") == 1)
        gaps = logs["timestamp"].unique().sort().diff().drop_nulls()
        shifts.append(
            dict(
                shift_start=start,
                last_tag_second=end,
                first_logon_second=logs["timestamp"].min(),
                last_logon_second=logs["timestamp"].max(),
                max_inter_logon_gap_seconds=gaps.max(),
                full_logons=len(logs),
                sampled_logons=len(prefix),
                tagged_terminals=len(observed_tags),
            )
        )
        for e in observed_tags.iter_rows(named=True):
            if (
                e["timestamp"],
                e["source_user"],
                e["source_host"],
                e["destination_host"],
            ) not in published:
                raise ValueError("No matching publisher tag")
            incoming, full = predecessors(logs, e)
            _, sparse = predecessors(prefix, e)
            old = tags.filter(pl.col("event_id") == e["event_id"]).row(0, named=True)
            if len(sparse) != old["noncycle_predecessors"]:
                raise ValueError("Sampled count disagrees with prior audit")
            eligible = e["success"] and e["source_host"] != e["destination_host"]
            results.append(
                dict(
                    shift_start=start,
                    event_id=e["event_id"],
                    timestamp=e["timestamp"],
                    source_host=e["source_host"],
                    destination_host=e["destination_host"],
                    eligible_terminal=eligible,
                    sampled_noncycle=len(sparse),
                    raw_incoming=incoming,
                    raw_noncycle=len(full),
                    covered=eligible and bool(len(full)),
                    latest_predecessor_event_id=full["event_id"][-1]
                    if eligible and len(full)
                    else None,
                    nearest_gap_seconds=e["timestamp"] - full["timestamp"].max()
                    if eligible and len(full)
                    else None,
                )
            )
    out.mkdir(exist_ok=True, parents=True)
    pl.DataFrame(results).sort("event_id").write_csv(out / "terminals.csv")
    pl.DataFrame(shifts).write_csv(out / "intervals.csv")
    summary = dict(
        tagged_terminals=len(tags),
        raw_reconciled_terminals=len(results),
        eligible_tagged_terminals=sum(r["eligible_terminal"] for r in results),
        sampled_covered_terminals=sum(
            r["eligible_terminal"] and r["sampled_noncycle"] > 0 for r in results
        ),
        continuous_covered_terminals=sum(r["covered"] for r in results),
        shift_intervals=len(intervals),
        unique_raw_logons_in_intervals=sum(r["full_logons"] for r in shifts),
        reconciled_sampled_logons=sum(r["sampled_logons"] for r in shifts),
        raw_sha256=RAW_SHA,
        redteam_sha256=RED_SHA,
        sample_test_member_sha256=TEST_SHA,
        prior_tag_coverage_sha256=TAG_SHA,
        raw_gzip_bytes=raw.stat().st_size,
        source="https://lanl.ma.ic.ac.uk/data/cyber1/",
        doi="10.17021/1179829",
        definition=(
            "Each inclusive interval starts at the archived eight-hour shift boundary and "
            "stops at its last tagged second. All LogOn rows are included. Directed successful "
            "A to B then B to C requires three different hosts and strictly increasing seconds. "
            "Every original sampled LogOn in these intervals is reconciled by zero-based LogOn "
            "ordinal and all normalized fields."
        ),
        interpretation=(
            "Label-directed structural availability. The publisher supplies a terminal event "
            "tag and does not identify its predecessor. Counts do not measure verified paths, "
            "precision, or ranking recall."
        ),
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=ROOT / ".build/observed-lanl-shifts")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(
                args.raw_dir / "auth.txt.gz", args.raw_dir / "redteam.txt.gz", args.out, args.cache
            ),
            indent=2,
        )
    )
