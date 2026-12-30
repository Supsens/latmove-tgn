"""Build a locked publisher-simulation truth ledger; audit previously frozen decisions."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from statistics import mean, median

import polars as pl

SOURCE_SHA = "ad04cf6263dee8939bb4a9ce356d14b1207c7dbe7ad80a6bae2721119515c347"
SOURCE_BYTES = 22_282_217
ORIGIN = datetime(2026, 5, 1)
TRAIN_END = 12 * 86_400
TEST_START = 15 * 86_400
PARTS = {
    "train": (
        0,
        TRAIN_END,
        71_891,
        "bf7c7120565eb570e996a31b02c99c7bf82044161288fb59b05ac223e45cb00d",
    ),
    "validation": (
        TRAIN_END,
        TEST_START,
        18_109,
        "92eae08b6d8bb10b48e97a01de7e81039f6c897f4795a7723b8588e127c0355a",
    ),
    "test": (
        TEST_START,
        30 * 86_400,
        90_000,
        "fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e",
    ),
}
COLUMNS = ("event_id", "timestamp", "label", "source_host", "destination_host")
TRUTH_SCHEMA = {
    "chain": pl.String,
    "event_id": pl.Int64,
    "timestamp": pl.Int64,
    "position": pl.Int64,
    "strict_contiguous": pl.Boolean,
}
PINNED_TRUTH_SHA = "d52e9fba95ef17da112fca2ae525cabf9a4299a934f73aed510ea8d8a1a69d7f"
PINNED_EVAL_RECEIPT_SHA = "e3644ca3c1b48daaf466b1f580c36e1eb1c7819e32d169c6d2899b6c7bfa9c2a"
ARMS = ("tgnn", "no_neighbors", "logistic", "history_xgb", "tgnn_xgb_stack", "tree_only_stack")
REGIMES = ("multi_source", "lanl_only")


@dataclass(frozen=True)
class RawMember:
    chain: str
    event_id: int
    timestamp: int
    source: str
    destination: str


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical_identity(rederived, canonical):
    if not rederived.select(COLUMNS).equals(canonical.select(COLUMNS)):
        raise ValueError("Published source rows do not match canonical ordered identity")


def read_source(source):
    if source.stat().st_size != SOURCE_BYTES or sha(source) != SOURCE_SHA:
        raise ValueError("Not the pinned Kaggle v2 source bytes")
    identities, members = [], []
    hosts = {}

    def pseudonym(value):
        value = value.strip()
        if value not in hosts:
            hosts[value] = hashlib.sha256(f"synthetic-auth-v2:host:{value}".encode()).hexdigest()
        return hosts[value]

    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            event_id = int(row["event_id"])
            elapsed = datetime.fromisoformat(row["timestamp"]) - ORIGIN
            if elapsed.microseconds or not 0 <= elapsed.total_seconds() < 30 * 86_400:
                raise ValueError("Unexpected source clock")
            timestamp = elapsed.days * 86_400 + elapsed.seconds
            raw_label, chain = row["is_malicious"], row["attack_chain_id"]
            if raw_label not in ("True", "False") or (raw_label == "True") != bool(chain):
                raise ValueError("Unexpected source label or chain coverage")
            src, dst = pseudonym(row["src_host"]), pseudonym(row["dst_host"])
            identities.append((event_id, timestamp, int(raw_label == "True"), src, dst))
            if chain:
                members.append(RawMember(chain, event_id, timestamp, src, dst))
    ordered = pl.DataFrame(identities, schema=COLUMNS, orient="row").sort("timestamp", "event_id")
    if ordered.height != 180_000 or ordered["event_id"].n_unique() != ordered.height:
        raise ValueError("Missing or repeated source event IDs")
    return ordered, members


def make_truth(members, test_start):
    development = {r.chain for r in members if r.timestamp < test_start}
    test = defaultdict(list)
    for r in members:
        if r.timestamp >= test_start:
            test[r.chain].append(r)
    rows = []
    counts = dict(
        test_members_before_filter=sum(map(len, test.values())),
        test_chains_before_filter=len(test),
        test_chains_spanning_development=0,
        excluded_crossing_test_members=0,
        test_only_self_loops=0,
        test_only_chains_without_directed_edges=0,
        eligible_test_chains=0,
        eligible_test_members=0,
        singleton_chains=0,
        earliest_tie_chains=0,
        any_tie_chains=0,
        strict_contiguous_multi_edge_chains=0,
    )
    for chain, candidates in test.items():
        if chain in development:
            counts["test_chains_spanning_development"] += 1
            counts["excluded_crossing_test_members"] += len(candidates)
            continue
        eligible = sorted(
            (r for r in candidates if r.source != r.destination),
            key=lambda r: (r.timestamp, r.event_id),
        )
        counts["test_only_self_loops"] += len(candidates) - len(eligible)
        if not eligible:
            counts["test_only_chains_without_directed_edges"] += 1
            continue
        n = len(eligible)
        times = [r.timestamp for r in eligible]
        contiguous = (
            n > 1
            and len(set(times)) == n
            and all(left.destination == right.source for left, right in pairwise(eligible))
        )
        counts["eligible_test_chains"] += 1
        counts["eligible_test_members"] += n
        counts["singleton_chains"] += n == 1
        counts["earliest_tie_chains"] += n > 1 and times[0] == times[1]
        counts["any_tie_chains"] += len(set(times)) != n
        counts["strict_contiguous_multi_edge_chains"] += contiguous
        alias = hashlib.sha256(f"multisite-path-truth-v1:{chain}".encode()).hexdigest()
        rows.extend(
            (alias, r.event_id, r.timestamp, pos, contiguous) for pos, r in enumerate(eligible, 1)
        )
    return pl.DataFrame(rows, schema=TRUTH_SCHEMA, orient="row").sort(
        "timestamp", "event_id"
    ), counts


def evaluate(truth, canonical, flags):
    """Return aggregate chain coverage for one complete, frozen Boolean flag ledger."""
    keys = ("event_id", "timestamp")
    if (
        flags.schema.get("flag") != pl.Boolean
        or flags["flag"].null_count()
        or flags.height != canonical.height
        or flags["event_id"].n_unique() != flags.height
        or not flags.select(keys).sort(keys).equals(canonical.select(keys).sort(keys))
    ):
        raise ValueError("Incomplete, duplicate, nonboolean or misaligned flag ledger")
    matched = truth.join(canonical.filter(pl.col("label") == 1).select(keys), on=keys, how="inner")
    if matched.height != truth.height or truth["event_id"].n_unique() != truth.height:
        raise ValueError(
            "Invalid truth ledger: nonpositive, duplicate, or unknown canonical events"
        )
    alerted = dict(flags.select("event_id", "flag").iter_rows())
    chains = defaultdict(list)
    contiguous = set(truth.filter(pl.col("strict_contiguous"))["chain"])
    for r in truth.sort("position").iter_rows(named=True):
        chains[r["chain"]].append((r["timestamp"], alerted[r["event_id"]]))
    out = dict(
        test_events=canonical.height,
        test_alerts=sum(alerted.values()),
        chains=len(chains),
        first_edge_alerted=0,
        first_edge_denominator=0,
        any_edge_alerted=0,
        all_members_alerted=0,
        all_alerted_strict_order=0,
        strict_order_denominator=0,
        multi_edge_all_alerted_strict_order=0,
        multi_edge_strict_order_denominator=0,
        strict_host_contiguous_denominator=len(contiguous),
        strict_host_contiguous_all_members_alerted=0 if contiguous else None,
    )
    ratios, delays = [], []
    for key, chain in chains.items():
        times = [t for t, _ in chain]
        hit_times = [t for t, flag in chain if flag]
        n, hits = len(chain), len(hit_times)
        ratios.append(hits / n)
        if n == 1 or times[0] < times[1]:
            out["first_edge_denominator"] += 1
            out["first_edge_alerted"] += chain[0][1]
        if hits:
            out["any_edge_alerted"] += 1
            delays.append(hit_times[0] - times[0])
        out["all_members_alerted"] += hits == n
        if key in contiguous:
            out["strict_host_contiguous_all_members_alerted"] += hits == n
        if len(set(times)) == n:
            out["strict_order_denominator"] += 1
            out["all_alerted_strict_order"] += hits == n
            if n > 1:
                out["multi_edge_strict_order_denominator"] += 1
                out["multi_edge_all_alerted_strict_order"] += hits == n
    return dict(
        out,
        missed_chains=len(chains) - out["any_edge_alerted"],
        macro_edge_overlap=mean(ratios) if ratios else None,
        median_hit_delay_seconds=median(delays) if delays else None,
        delay_denominator=len(delays),
    )


def comparison_rows(truth, canonical, decisions, *, arms=ARMS):
    """Compare every fixed arm on exactly the same canonical test events and chain truth."""
    keys = ("event_id", "timestamp", "label")
    canonical_keys = canonical.select(keys).sort(keys)
    rows = []
    for regime, ledger in decisions.items():
        if not ledger.select(keys).sort(keys).equals(canonical_keys):
            raise ValueError(f"{regime} decision event, clock, or label alignment mismatch")
        for arm in arms:
            flags = ledger.select("event_id", "timestamp", pl.col(f"flag_{arm}").alias("flag"))
            rows.append(dict(regime=regime, arm=arm, **evaluate(truth, canonical, flags)))
    return rows


def rebuild_comparison(canonical_path, truth_path, decision_root, pins, output):
    """Read only the fixed inputs and generate a new aggregate CSV without overwriting."""
    if sha(canonical_path) != PARTS["test"][3] or sha(truth_path) != PINNED_TRUTH_SHA:
        raise ValueError("Canonical test or test-only chain truth digest mismatch")
    if set(pins) != set(REGIMES):
        raise ValueError("Expected digest pins for both registered regimes")
    canonical = pl.read_parquet(canonical_path, columns=["event_id", "timestamp", "label"])
    truth = pl.read_parquet(truth_path)
    decisions = {}
    for regime in REGIMES:
        file = decision_root / f"{regime}-synthetic_time.parquet"
        if sha(file) != pins[regime]:
            raise ValueError(f"Frozen {regime} decision ledger digest mismatch")
        decisions[regime] = pl.read_parquet(file)
    rows = comparison_rows(truth, canonical, decisions)
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def build(source, canonical_root, output):
    ordered, members = read_source(source)
    for name, (start, end, size, expected_sha) in PARTS.items():
        parquet = canonical_root / f"{name}.parquet"
        if sha(parquet) != expected_sha:
            raise ValueError(f"Canonical {name} SHA-256 mismatch")
        expected = ordered.filter(pl.col("timestamp").is_between(start, end, closed="left"))
        if expected.height != size:
            raise ValueError(f"Published {name} partition count mismatch")
        canonical_identity(expected, pl.read_parquet(parquet, columns=COLUMNS))
    truth, counts = make_truth(members, TEST_START)
    output.mkdir(parents=True, exist_ok=True)
    if any((output / name).exists() for name in ("truth.parquet", "truth-receipt.json")):
        raise FileExistsError("Existing chain truth will not be overwritten")
    truth_path = output / "truth.parquet"
    truth.write_parquet(truth_path)
    receipt = dict(
        source="codewithdaniel1/synthetic-enterprise-auth-logs/2",
        source_sha256=SOURCE_SHA,
        source_bytes=SOURCE_BYTES,
        canonical_sha256={k: p[3] for k, p in PARTS.items()},
        canonical_cols_exactly_matched=list(COLUMNS),
        chronologically_verified_all_rows=ordered.height,
        truth_sha256=sha(truth_path),
        source_distinct_chains=len({r.chain for r in members}),
        **counts,
    )
    with (output / "truth-receipt.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return receipt


def publish(canonical_root, decision_root, output):
    retained = Path(__file__).resolve().parent
    upstream = decision_root / "receipt.json"
    if sha(upstream) != PINNED_EVAL_RECEIPT_SHA:
        raise ValueError("Unexpected upstream frozen evaluation receipt")
    source_receipt = json.loads(upstream.read_text(encoding="utf-8"))
    pins = {
        regime: source_receipt["files"][f"{regime}-synthetic_time.parquet"] for regime in REGIMES
    }
    output.mkdir(parents=True, exist_ok=True)
    comparison_path, receipt_path = output / "comparison.csv", output / "comparison-receipt.json"
    if comparison_path.exists() or receipt_path.exists():
        raise FileExistsError("Existing chain comparison will not be overwritten")
    rows = rebuild_comparison(
        canonical_root / "test.parquet",
        retained / "truth.parquet",
        decision_root,
        pins,
        comparison_path,
    )
    receipt = dict(
        canonical_test_sha256=PARTS["test"][3],
        truth_sha256=PINNED_TRUTH_SHA,
        truth_receipt_sha256=sha(retained / "truth-receipt.json"),
        protocol_sha256=sha(retained / "PROTOCOL.md"),
        analysis_code_sha256=sha(Path(__file__)),
        frozen_evaluation_receipt_sha256=PINNED_EVAL_RECEIPT_SHA,
        decision_ledger_sha256=pins,
        comparison_sha256=sha(comparison_path),
        rows=len(rows),
        directed_path_accuracy_available=False,
        endpoint=(
            "Publisher-group event retrieval; no predicted grouping or link/path reconstruction"
        ),
    )
    with receipt_path.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    origin = parser.add_mutually_exclusive_group(required=True)
    origin.add_argument("--source", type=Path)
    origin.add_argument("--decisions", type=Path)
    parser.add_argument("--canonical", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = (
        build(args.source, args.canonical, args.output)
        if args.source
        else publish(args.canonical, args.decisions, args.output)
    )
    print(json.dumps(result, indent=2))
