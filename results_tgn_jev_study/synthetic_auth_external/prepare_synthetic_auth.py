"""Prepare all rows of the pinned public synthetic-auth dataset on Kaggle."""

import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import astuple, dataclass
from datetime import datetime, timezone
import hashlib
from itertools import groupby
import json
from pathlib import Path

import polars as pl


SOURCE = "codewithdaniel1/synthetic-enterprise-auth-logs/2"
FILENAME = "synthetic_auth_events_180000.csv"
SOURCE_BYTES = 22_282_217
SOURCE_MD5 = "638fe64b49f90200827f04c88db750a6"
ORIGIN = datetime(2026, 5, 1)
TRAIN_END = datetime(2026, 5, 13)
VALIDATION_END = datetime(2026, 5, 16)
END = datetime(2026, 5, 31)
WARMUP_END = datetime(2026, 5, 8)
PARTITIONS = ("train", "validation", "test")
REQUIRED = (
    "event_id", "timestamp", "user_id", "user_role", "src_host", "src_subnet", "dst_host",
    "auth_protocol", "logon_type", "auth_result", "is_domain_controller_target", "is_malicious",
    "attack_chain_id", "mitre_technique",
)
FEATURES = (
    "feature_pair_count", "feature_source_recency", "feature_destination_recency",
    "feature_source_fan_out", "feature_destination_fan_in", "feature_source_failure_rate",
    "feature_authentication_type_id", "feature_logon_type_id", "feature_self_loop",
    "feature_current_failure", "feature_pair_recency",
)
ARCHIVED_LANL_TRAIN_SHA256 = "c91ef36b9c0f95b6c3bf572ade49680b128c795da72fa617f266092c321d4c88"
AUTH = dict(zip(("?", "kerberos", "microsoft_authentication_pack", "microsoft_authentication_packa",
                 "microsoft_authentication_packag", "microsoft_authentication_package",
                 "microsoft_authentication_package_", "microsoft_authentication_package_v",
                 "microsoft_authentication_package_v1", "microsoft_authentication_package_v1_",
                 "microsoft_authentication_package_v1_0", "ntlm", "negotiate"), range(1, 14), strict=True))
LOGON = dict(zip(("?", "batch", "cachedinteractive", "interactive", "network", "networkcleartext",
                  "newcredentials", "remoteinteractive", "service", "unlock"), range(1, 11), strict=True))
WINDOW = 3600


@dataclass(frozen=True, slots=True)
class Event:
    event_id: int
    timestamp: int
    source_user: str
    source_host: str
    destination_host: str
    authentication_type: str
    logon_type: str
    success: bool
    label: int


def parse_bool(value):
    if value not in {"True", "False"}:
        raise ValueError(f"Invalid CSV Boolean: {value!r}")
    return value == "True"


def split_name(value):
    if not ORIGIN <= value < END:
        raise ValueError("Time outside published May 1–30 simulation")
    return "train" if value < TRAIN_END else ("validation" if value < VALIDATION_END else "test")


def hash_path(path, algorithm="sha256"):
    with path.open("rb") as file:
        return hashlib.file_digest(file, algorithm).hexdigest()


def pseudonymizer(namespace):
    cache = {}

    def pseudonym(value):
        value = value.strip()
        if not value:
            raise ValueError("Cannot encode empty structural identifier")
        if value not in cache:
            cache[value] = hashlib.sha256(f"synthetic-auth-v2:{namespace}:{value}".encode()).hexdigest()
        return cache[value]

    return pseudonym


def read_source(source):
    host, user = pseudonymizer("host"), pseudonymizer("user")
    rows, chains, daily, techniques = [], defaultdict(set), defaultdict(Counter), defaultdict(Counter)
    ids, previous, subsecond = set(), None, 0
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != REQUIRED:
            raise ValueError(f"Unexpected input schema: {reader.fieldnames}")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Wrong number of CSV fields")
            dt = datetime.fromisoformat(row["timestamp"])
            split = split_name(dt)
            if previous is not None and dt < previous:
                raise ValueError("The pinned source is not chronological")
            previous = dt
            event_id = int(row["event_id"])
            if event_id <= 0 or event_id in ids:
                raise ValueError("Event ID is not unique and positive")
            ids.add(event_id)
            label = int(parse_bool(row["is_malicious"]))
            result = row["auth_result"].strip().casefold()
            if result not in {"success", "fail", "failure", "failed"}:
                raise ValueError(f"Unexpected authentication result: {result!r}")
            chain, technique = row["attack_chain_id"], row["mitre_technique"]
            if label:
                if not chain or technique not in {"T1078", "T1021"}:
                    raise ValueError("Malicious row lacks a published attack-chain/technique annotation")
                chains[chain].add(split)
                techniques[split][technique] += 1
            elif chain or technique:
                raise ValueError("Benign source row contains a positive-only annotation")
            timestamp = int((dt - ORIGIN).total_seconds())
            subsecond += int(dt.microsecond > 0)
            daily[dt.date().isoformat()]["rows"] += 1
            daily[dt.date().isoformat()]["positives"] += label
            rows.append(Event(event_id, timestamp, user(row["user_id"]), host(row["src_host"]),
                              host(row["dst_host"]), row["auth_protocol"].strip(), row["logon_type"].strip(),
                              result == "success", label))

    rows.sort(key=lambda row: (row.timestamp, row.event_id))
    crossings = Counter("->".join(x for x in PARTITIONS if x in splits) for splits in chains.values() if len(splits) > 1)
    return rows, {
        "chronological_raw_source": True, "distinct_chains": len(chains),
        "chain_split_crossings": dict(crossings), "subsecond_source_rows": subsecond,
        "per_day": {date: dict(stats) for date, stats in sorted(daily.items())},
        "positive_technique_counts_audit_only": {k: dict(v) for k, v in techniques.items()},
    }


class RollingPeers:
    def __init__(self):
        self.history = defaultdict(deque)
        self.counts = defaultdict(Counter)

    def peers(self, key, time):
        entries, counts = self.history[key], self.counts[key]
        cutoff = time - WINDOW
        while entries and entries[0][0] < cutoff:
            _, peer = entries.popleft()
            counts[peer] -= 1
            if counts[peer] == 0:
                del counts[peer]
        return len(counts)

    def observe(self, key, peer, time):
        self.history[key].append((time, peer))
        self.counts[key][peer] += 1


def causal_features(rows):
    pair_count, totals, failures = Counter(), Counter(), Counter()
    pair_time, src_time, dst_time = {}, {}, {}
    source_peers, dest_peers = RollingPeers(), RollingPeers()
    for timestamp, batch in groupby(rows, key=lambda row: row.timestamp):
        batch = list(batch)
        for e in batch:
            s, d = e.source_host, e.destination_host
            pair = (s, d)
            yield tuple(map(float, (
                pair_count[pair], timestamp - src_time[s] if s in src_time else -1,
                timestamp - dst_time[d] if d in dst_time else -1, source_peers.peers(s, timestamp),
                dest_peers.peers(d, timestamp), failures[s] / totals[s] if totals[s] else 0,
                AUTH.get(e.authentication_type.strip().casefold(), 0),
                LOGON.get(e.logon_type.strip().casefold(), 0),
                s == d, not e.success, timestamp - pair_time[pair] if pair in pair_time else -1,
            )))
        for e in batch:
            s, d = e.source_host, e.destination_host
            pair = (s, d)
            pair_count[pair] += 1
            totals[s] += 1
            failures[s] += int(not e.success)
            pair_time[pair] = src_time[s] = dst_time[d] = timestamp
            source_peers.observe(s, d, timestamp)
            dest_peers.observe(d, s, timestamp)


def relative_cutoff(value):
    return int((value - ORIGIN).total_seconds())


def convert(source, output):
    stamp = datetime.now(timezone.utc).isoformat()
    if source.name != FILENAME or source.stat().st_size != SOURCE_BYTES or hash_path(source, "md5") != SOURCE_MD5:
        raise ValueError("CSV fails the pinned Kaggle v2 file name, byte size or upstream MD5")
    raw_sha = hash_path(source)
    rows, audit = read_source(source)
    if len(rows) != 180_000 or sum(row.label for row in rows) != 64_860:
        raise ValueError("Actual release counts do not match the publisher's declared cohort")
    if any(row.label for row in rows if row.timestamp < relative_cutoff(WARMUP_END)):
        raise ValueError("Publisher's first seven benign warmup days contain positive labels")
    if sum(row.timestamp < relative_cutoff(WARMUP_END) for row in rows) != 42_000:
        raise ValueError("Publisher's 42,000-row warmup does not match the CSV")
    feature_data = list(causal_features(rows))
    schema = {
        "event_id": pl.Int64, "timestamp": pl.Int64, "source_user": pl.String,
        "source_host": pl.String, "destination_host": pl.String,
        "authentication_type": pl.String, "logon_type": pl.String, "success": pl.Boolean,
        "label": pl.Int64, **dict.fromkeys(FEATURES, pl.Float64),
    }
    frame = pl.DataFrame((astuple(row) + f for row, f in zip(rows, feature_data, strict=True)),
                         schema=schema, orient="row")
    a, b = relative_cutoff(TRAIN_END), relative_cutoff(VALIDATION_END)
    parts = (
        frame.filter(pl.col("timestamp") < a),
        frame.filter(pl.col("timestamp").is_between(a, b, closed="left")),
        frame.filter(pl.col("timestamp") >= b),
    )
    if parts[2].height != 90_000 or parts[2]["label"].sum() != 42_300:
        raise ValueError("Converted test differs from publisher's frozen 90,000-row held-out period")
    if any(set(part["label"].unique()) != {0, 1} for part in parts):
        raise ValueError("Chronological fit, validation, and test all require positive and negative rows")
    if any(x["timestamp"].max() >= y["timestamp"].min() for x, y in zip(parts, parts[1:])):
        raise ValueError("No timestamp may cross split boundaries")

    output.mkdir(parents=True, exist_ok=False)
    parquet_sha, ids_sha, counts, ranges, unknown = {}, {}, {}, {}, {}
    for name, part in zip(PARTITIONS, parts, strict=True):
        target = output / f"{name}.parquet"
        part.write_parquet(target)
        parquet_sha[target.name] = hash_path(target)
        ids_sha[name] = hashlib.sha256("".join(f"{key}\n" for key in part["event_id"]).encode()).hexdigest()
        positives = part["label"].sum()
        counts[name] = {"rows": part.height, "positives": positives, "negatives": part.height - positives}
        ranges[name] = [part["timestamp"].min(), part["timestamp"].max()]
        unknown[name] = {feature: part.filter(pl.col(feature) == 0).height
                         for feature in ("feature_authentication_type_id", "feature_logon_type_id")}

    identity = {
        "source": SOURCE, "file": FILENAME, "raw_sha256": raw_sha, "raw_bytes": SOURCE_BYTES,
        "upstream_md5": SOURCE_MD5,
        "split_boundaries": {"origin": ORIGIN.isoformat(), "train_end": TRAIN_END.isoformat(),
                             "validation_end": VALIDATION_END.isoformat(), "end": END.isoformat()},
        "time_policy": "Synthetic timezone-naive civil source, grouped by elapsed integer seconds from origin before observe",
        "feature_columns": list(FEATURES), "fan_window_seconds": WINDOW,
        "feature_case_policy": "Trim and casefold enum lookup; unseen enum maps to 0",
        "auth_type_ids": AUTH, "logon_type_ids": LOGON, "lanl_vocabulary_verified_train_sha256": ARCHIVED_LANL_TRAIN_SHA256,
        "identities": "Host and user pseudonyms used solely for graph grouping; IDs, timestamps and label separate from model inputs",
        "target": "Published synthetic is_malicious labels, no real-world traffic claim",
        "preprocessing_version": "synthetic-auth-matched-eleven/v1",
        "event_id_sha256": ids_sha,
    }
    manifest = {
        **identity, "dataset_hash": hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest(),
        "parquet_sha256": parquet_sha, "split_counts": {k: v["rows"] for k, v in counts.items()},
        "positive_counts": {k: v["positives"] for k, v in counts.items()},
        "sample_sizes": counts, "split_timestamp_ranges": ranges, "unrecognized_feature_category_counts": unknown,
        "audit": audit, "scope": "Independent synthetic controlled benchmark; no production validation",
        "label_and_excluded_predictors": ["is_malicious", "attack_chain_id", "mitre_technique", "user_role",
                                         "src_subnet", "is_domain_controller_target", "phase", "raw_identities"],
        "started_utc": stamp, "finished_utc": datetime.now(timezone.utc).isoformat(),
        "polars_version": pl.__version__,
        "preparer_sha256": hash_path(Path(__file__)),
    }
    with (output / "manifest.json").open("x", encoding="utf-8") as file:
        file.write(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path, default=Path("/kaggle/working/synthetic-auth"))
    args = parser.parse_args()
    source = args.source
    if source is None:
        files = list(Path("/kaggle/input").rglob(FILENAME))
        if len(files) != 1:
            raise ValueError(f"Expected exactly one Kaggle-mounted {FILENAME}, found {len(files)}")
        source = files[0]
    out = convert(source, args.output)
    print(json.dumps({key: out[key] for key in ("dataset_hash", "sample_sizes", "parquet_sha256", "audit")}, indent=2), flush=True)
