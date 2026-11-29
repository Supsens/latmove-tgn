"""CPU-only footer/label audit and optional full-population authentication analysis."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import sys
import time

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq


DATASET = "omniaayman1/comprehensive-multi-source-cyber-security-events"
EXPECTED = {"auth": 1_051_430_459, "proc": 426_045_096, "flows": 129_977_412,
            "dns": 40_821_591, "redteam": 749}
PARTS = {"auth": 8, "proc": 3, "flows": 1, "dns": 1, "redteam": 1}
EXPECTED_TOTAL = 1_648_275_307
REDTEAM_KEY_SHA = "fc5e7b4df893b3a3d0caa01f7cadb3583f1129f994fb9f2881341575171f5239"
DAY = 86_400
TRAIN_END = 14 * DAY
VALIDATION_END = 21 * DAY
DAY30 = 30 * DAY
KEYS = ("timestamp", "src_user", "src", "dst")
PROFILE = ("auth_type", "logon_type", "result", "self_loop")
NORMAL_NAMES = {
    "timestamp": ("timestamp", "time", "relative_time", "start_time", "start", "ts"),
    "src_user": ("source_user", "source_user_domain", "src_user", "src_user_domain",
                 "user", "user_domain", "username", "source_user_at_domain"),
    "src": ("source_computer", "src_computer", "source_comp", "src_comp", "source_host",
            "src_host", "source", "src", "source_machine", "src_machine"),
    "dst": ("destination_computer", "dest_computer", "dst_computer", "destination_comp", "dest_comp",
            "dst_comp", "destination_host", "dest_host", "dst_host", "destination", "dest", "dst",
            "destination_machine", "dest_machine"),
    "auth_type": ("authentication_type", "auth_type", "authentication"),
    "logon_type": ("logon_type", "login_type", "login", "logon"),
    "orientation": ("authentication_orientation", "auth_orientation", "orientation", "auth_orient"),
    "result": ("result", "authentication_result", "success_failure", "success", "status",
               "is_success", "auth_result"),
}


def utc():
    return datetime.now(timezone.utc).isoformat()


def candidates(root, source):
    return sorted((root / source).glob("*.parquet"))


def locate_root():
    mounted = Path("/kaggle/input")
    choices = [p for p in mounted.rglob("lanl_parquet") if (p / "auth").is_dir()]
    if len(choices) != 1:
        raise ValueError(f"Expected one mounted standalone LANL Parquet dataset, found {len(choices)}")
    return choices[0]


def normalize(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def field_map(schema, required):
    available = {normalize(c): c for c in schema}
    if len(available) != len(schema):
        raise ValueError(f"Ambiguous normalized fields: {schema}")
    fields = {}
    for name in required:
        known = [available[key] for alias in NORMAL_NAMES[name] if (key := normalize(alias)) in available]
        if len(known) != 1:
            raise ValueError(f"Expected one unambiguous {name} column, observed {schema}")
        fields[name] = known[0]
    return fields


def row_group_bounds(file, timestamp):
    minimums, maximums = [], []
    index = file.schema.names.index(timestamp)
    for i in range(file.metadata.num_row_groups):
        statistics = file.metadata.row_group(i).column(index).statistics
        if (statistics is None or not statistics.has_min_max
                or type(statistics.min) is not int or type(statistics.max) is not int
                or statistics.null_count != 0):
            return None, None
        minimums.append(statistics.min)
        maximums.append(statistics.max)
    return (min(minimums), max(maximums)) if minimums else (None, None)


def redteam_rows(root):
    source = candidates(root, "redteam")
    if len(source) != 1:
        raise ValueError("Expected exactly one redteam Parquet file")
    parquet = pq.ParquetFile(source[0])
    mapping = field_map(parquet.schema_arrow.names, KEYS)
    table = parquet.read(columns=list(mapping.values()))
    columns = [table[mapping[name]].to_pylist() for name in KEYS]
    rows = []
    for t, user, src, dst in zip(*columns, strict=True):
        if type(t) is not int or t < 1 or any(type(s) is not str or not s.strip() for s in (user, src, dst)):
            raise ValueError("Invalid relative timestamp or label identifier")
        rows.append((t, user.strip(), src.strip(), dst.strip()))
    return rows


def census(root):
    results, issues = {}, []
    for name, expected in EXPECTED.items():
        observed, minima, maxima = [], [], []
        files = candidates(root, name)
        if len(files) != PARTS[name]:
            issues.append(f"{name}: expected {PARTS[name]} files, found {len(files)}")
        for path in files:
            parquet = pq.ParquetFile(path)
            names = parquet.schema_arrow.names
            try:
                mapping = field_map(names, ("timestamp",))
                low, high = row_group_bounds(parquet, mapping["timestamp"])
            except ValueError as error:
                issues.append(f"{name}/{path.name}: {error}")
                low, high = None, None
            if low is None:
                issues.append(f"{name}/{path.name}: incomplete integer timestamp footer statistics")
            else:
                minima.append(low)
                maxima.append(high)
                if low < 1 or high > 58 * DAY:
                    issues.append(f"{name}/{path.name}: time bounds do not fit a relative 58-day epoch")
            observed.append({
                "file": str(path.relative_to(root)), "bytes": path.stat().st_size,
                "rows": parquet.metadata.num_rows, "row_groups": parquet.metadata.num_row_groups,
                "min_timestamp": low, "max_timestamp": high,
                "schema": {field.name: str(field.type) for field in parquet.schema_arrow},
            })
        count = sum(f["rows"] for f in observed)
        if count != expected:
            issues.append(f"{name}: expected {expected} raw-source rows, mounted footers report {count}")
        results[name] = {
            "rows": count, "expected_rows": expected, "files": observed,
            "min_timestamp": min(minima, default=None), "max_timestamp": max(maxima, default=None),
        }
    if results["auth"]["min_timestamp"] != 1 or (results["auth"]["max_timestamp"] or 0) <= 57 * DAY:
        issues.append("Authentication footer bounds do not cover the start and end of the published 58-day interval")
    try:
        labels = redteam_rows(root)
        canonical = "".join(",".join(map(str, row)) + "\n" for row in sorted(labels)).encode()
        digest = hashlib.sha256(canonical).hexdigest()
        keys = set(labels)
        label_summary = {
            "rows": len(labels), "unique_keys": len(keys), "duplicate_rows": len(labels) - len(keys),
            "min_timestamp": min((row[0] for row in labels), default=None),
            "max_timestamp": max((row[0] for row in labels), default=None),
            "post_day_30_rows": sum(row[0] >= DAY30 for row in labels),
            "canonical_key_sha256": digest,
        }
        if ((len(labels), len(keys), label_summary["min_timestamp"], label_summary["max_timestamp"])
                != (749, 715, 150_885, 2_557_047) or digest != REDTEAM_KEY_SHA):
            issues.append("Parsed red-team rows do not match the published canonical key multiset")
    except (OSError, ValueError, pa.ArrowInvalid) as error:
        label_summary = {"error": str(error)}
        issues.append("Red-team verification failed")
    total = sum(result["rows"] for result in results.values())
    if total != EXPECTED_TOTAL:
        issues.append("Grand total disagrees with the official public release")
    return {
        "coverage_passed": not issues, "issues": issues, "mount": str(root),
        "scope": "Footer row counts and timestamp statistics plus direct red-team-key verification; not raw-byte equality",
        "dataset": DATASET, "total_parquet_rows": total, "expected_total": EXPECTED_TOTAL,
        "sources": results, "redteam": label_summary,
    }


def auth_view(root):
    files = candidates(root, "auth")
    if not files:
        raise ValueError("No authentication shards")
    fields = field_map(pq.ParquetFile(files[0]).schema_arrow.names,
                       (*KEYS, "auth_type", "logon_type", "orientation", "result"))
    extra = {"orientation": pl.String, "auth_type": pl.String,
             "logon_type": pl.String, "result": pl.String}
    view = pl.scan_parquet(files, cache=False).select(
        pl.col(column).cast(pl.Int64).alias(key) if key == "timestamp"
        else pl.col(column).cast(extra.get(key, pl.String)).alias(key)
        for key, column in fields.items()
    )
    return view.filter(pl.col("orientation") == "LogOn").with_columns(
        (pl.col("src").str.strip_chars() == pl.col("dst").str.strip_chars()).alias("self_loop"),
        pl.col("result").str.strip_chars().replace("Failure", "Fail"),
    )


def grouped_profiles(view):
    frame = view.group_by(*PROFILE).agg(pl.len().alias("n")).collect(engine="streaming")
    profiles = Counter({tuple(row[:-1]): row[-1] for row in frame.iter_rows()})
    if not profiles or any(profile[2] not in {"Success", "Fail"} or profile[3] is None for profile in profiles):
        raise ValueError("No eligible events or unsupported result/host encoding in eligible LogOn data")
    return profiles


def label_matches(view, labels):
    times = sorted({row[0] for row in labels})
    keys = pl.DataFrame(sorted(labels), schema=dict(zip(KEYS, [pl.Int64, pl.String, pl.String, pl.String])),
                        orient="row")
    matches = (view.filter(pl.col("timestamp").is_in(times))
               .with_columns(pl.col("src_user", "src", "dst").str.strip_chars())
               .join(keys.lazy(), on=KEYS, how="inner")
               .group_by(*KEYS, *PROFILE).agg(pl.len().alias("n"))
               .collect(engine="streaming"))
    by_key = defaultdict(Counter)
    for row in matches.iter_rows():
        by_key[tuple(row[:len(KEYS)])][tuple(row[len(KEYS):-1])] += row[-1]
    return by_key


def count_rank(profiles, train, labels, period):
    total, positives = Counter(), Counter()
    ambiguous = 0
    for key, groups in labels.items():
        if not period(key[0]):
            continue
        if sum(groups.values()) > 1:
            ambiguous += sum(groups.values())
            profiles.subtract(groups)
        else:
            positives.update(groups)
    pos_scores = Counter()
    for profile, n in profiles.items():
        known = positives[profile]
        if n < known or n < 0:
            raise ValueError("Label reconciliation exceeds the actual authentication population")
        if not n:
            continue
        score = -train[profile]  # rarer training profiles rank higher; no floating-point ranking ties
        total[score] += n
        pos_scores[score] += known
    if sum(pos_scores.values()) != sum(positives.values()):
        raise ValueError("A unique matched label is missing from the aggregated population")
    return total, pos_scores, ambiguous


def threshold_at_budget(totals, budget):
    target = sum(totals.values()) * budget // 1_000_000
    count = 0
    for score, n in sorted(totals.items(), reverse=True):
        if count + n == target:
            return score, "inclusive", target
        if count + n > target:
            return score, "strict", count
        count += n
    raise ValueError("Validation population is empty or alert budget is invalid")


def score_metrics(totals, positives, excluded, threshold, semantics):
    n, pos = sum(totals.values()), sum(positives.values())
    cumulative, known, ap = 0, 0, 0.0
    for score, count in sorted(totals.items(), reverse=True):
        cumulative += count
        hits = positives[score]
        known += hits
        if pos:
            ap += hits / pos * known / cumulative
    alerts = sum(count for score, count in totals.items()
                 if score > threshold or (semantics == "inclusive" and score == threshold))
    hits = sum(count for score, count in positives.items()
               if score > threshold or (semantics == "inclusive" and score == threshold))
    return {
        "events": n, "published_positives": pos, "excluded_ambiguous_auth_rows": excluded,
        "average_precision": ap if pos else None,
        "alerts": alerts, "published_hits": hits, "unmatched_alerts": alerts - hits,
        "precision": hits / alerts if alerts and pos else None,
        "recall": hits / pos if pos else None,
        "alerts_per_million": alerts * 1_000_000 / n if n else None,
    }


def run_suffix(root, budget=1_000):
    start = time.monotonic()
    scan = auth_view(root)
    labels = set(redteam_rows(root))
    print("Fitting unsupervised profile frequencies using the earlier authentication window.", flush=True)
    train = grouped_profiles(scan.filter(pl.col("timestamp") < TRAIN_END))
    print("Reconciling exact published keys only for retrospective metrics.", flush=True)
    matches = label_matches(scan, labels)
    print("Freezing threshold on the full middle validation window.", flush=True)
    validation = count_rank(grouped_profiles(scan.filter(
        pl.col("timestamp").is_between(TRAIN_END, VALIDATION_END, closed="left"))),
        train, matches, lambda t: TRAIN_END <= t < VALIDATION_END)
    threshold, semantics, achieved = threshold_at_budget(validation[0], budget)
    print("Scoring all later eligible authentications at the frozen rule.", flush=True)
    v1 = count_rank(grouped_profiles(scan.filter(
        pl.col("timestamp").is_between(VALIDATION_END, DAY30, closed="left"))),
        train, matches, lambda t: VALIDATION_END <= t < DAY30)
    v2 = count_rank(grouped_profiles(scan.filter(pl.col("timestamp") >= DAY30)),
                    train, matches, lambda t: t >= DAY30)
    total = (v1[0] + v2[0], v1[1] + v2[1], v1[2] + v2[2])
    val = score_metrics(*validation, threshold, semantics)
    if val["alerts"] != achieved:
        raise ValueError("Validation threshold disagrees with achieved alert count")
    return {
        "scope": "Full eligible LogOn population from the Kaggle Parquet conversion; independent of the sampled Kev benchmark",
        "fit": "Label-blind count by authentication type, logon type, current result and equality of directed endpoints; score is negative training count",
        "label_policy": "Exact relative time/source user/source host/destination host, deduplicated published keys; exclude ambiguous matching authentication rows",
        "unknown_policy": "Unmatched status is unknown; label-based metrics proxy published annotation membership.",
        "window_boundaries_exclusive": {"train_end": TRAIN_END, "validation_end": VALIDATION_END, "day30": DAY30},
        "train": {"events": sum(train.values()), "distinct_profiles": len(train)},
        "label_matching": {
            "unique_keys": len(labels), "uniquely_matched": sum(sum(c.values()) == 1 for c in matches.values()),
            "ambiguous_keys": sum(sum(c.values()) > 1 for c in matches.values()),
            "unmatched_keys": len(labels) - len(matches),
        },
        "validation": {**val, "threshold": threshold, "threshold_semantics": semantics, "target_per_million": budget},
        "test_days_21_to_30": score_metrics(*v1, threshold, semantics),
        "test_day_30_onward": score_metrics(*v2, threshold, semantics),
        "test_combined_suffix": score_metrics(*total, threshold, semantics),
        "elapsed_seconds": time.monotonic() - start,
    }


def write_json(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, allow_nan=False)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output", type=Path, default=Path("/kaggle/working/lanl58"))
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    root = args.root if args.root is not None else locate_root()
    args.output.mkdir(exist_ok=False, parents=True)
    stamp = utc()
    report = census(root)
    report["runtime"] = {
        "started_utc": stamp, "finished_utc": utc(), "python": sys.version.split()[0],
        "platform": platform.platform(), "pyarrow": pa.__version__, "polars": pl.__version__,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    write_json(args.output / "census.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "sources"}, indent=2), flush=True)
    if not report["coverage_passed"]:
        return 1
    if args.baseline:
        started = utc()
        result = run_suffix(root)
        result["started_utc"] = started
        result["finished_utc"] = utc()
        write_json(args.output / "suffix.json", result)
        print(json.dumps(result, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
