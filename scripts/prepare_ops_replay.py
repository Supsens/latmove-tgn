"""Package a bounded, reproducible slice of verified LANL replay evidence."""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from typing import Any

import polars as pl

from scripts.analyst_queue import _DATA, _DATA_HASHES, _archive, _verified_bytes

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("demo/ops-data/seed.json")
RADIUS = 3600
ORIGIN = "LANL replay"
TIME_KIND = "elapsed"
Record = dict[str, Any]


def _hosts(row: Record) -> set[str]:
    return {row["source_host"], row["destination_host"]}


def _nearby(rows: list[Record], timestamp: int) -> list[Record]:
    return sorted(rows, key=lambda r: (abs(r["timestamp"] - timestamp), r["event_id"]))


def _neighbors(rows: list[Record], host: str, limit: int, exclude: set[str]) -> list[Record]:
    result: list[Record] = []
    seen = set(exclude) | {host}
    for row in rows:
        hosts = _hosts(row)
        if host not in hosts or not (hosts - seen):
            continue
        result.append(row)
        seen.update(hosts)
        if len(result) == limit:
            break
    return result


def build_replay(root: Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    cases, provenance = _archive(root)
    if len(cases) != 7:
        raise ValueError("Expected the exact seven verified archived TGN flags")
    test = pl.read_parquet(io.BytesIO(_verified_bytes(
        root, _DATA / "test.parquet", _DATA_HASHES["test.parquet"],
    )), columns=["event_id", "timestamp", "source_host", "destination_host", "source_user",
                "authentication_type", "success"])
    alert_ids = {int(key) for key in cases}
    alert_hosts = {case[k] for case in cases.values() for k in ("source", "destination")}
    sample = {r["event_id"]: r for r in test.filter(pl.col("event_id").is_in(alert_ids))
              .iter_rows(named=True)}
    alerts = []
    for case in cases.values():
        ts, src, dst = case["timestamp"], case["source"], case["destination"]
        window = (test.filter(pl.col("timestamp").is_between(ts - RADIUS, ts + RADIUS))
                  .filter(~pl.col("event_id").is_in(alert_ids)).to_dicts())
        before = _nearby([r for r in window if r["timestamp"] < ts], ts)
        after = _nearby([r for r in window if r["timestamp"] > ts], ts)
        # Keep actual preceding traffic from the flagged pair when it exists and diversify
        # incident edges before/after the flag instead of over-sampling the busiest hub.
        chosen = [r for r in before if r["source_host"] == src
                  and r["destination_host"] == dst][:3]
        for host, count in ((src, 3), (dst, 4)):
            nearby_hosts = _neighbors(before, host, count, alert_hosts)
            chosen.extend(nearby_hosts)
            after_edges = _neighbors(after, host, 2, alert_hosts)
            chosen.extend(after_edges)
            # Follow one observed branch per endpoint when possible, still strictly before
            # the flag and within this same local window. No inferred or virtual edges.
            if nearby_hosts:
                branch = next(iter(_hosts(nearby_hosts[0]) - {host}))
                chosen.extend(_neighbors(before, branch, 1, alert_hosts))
        sample.update((r["event_id"], r) for r in chosen)
        alerts.append({
            "id": case["id"], "event_id": str(case["event_id"]),
            "title": "Authentication flagged for review",
            "reason": "The archived TGN flagged this observed authentication. "
                      "The flag does not establish compromise.",
            "source": src, "destination": dst, "timestamp": ts,
            "origin": ORIGIN, "time_kind": TIME_KIND, "detector": "Archived TGN",
            "score": case["score"], "threshold": case["threshold"],
            "evidence_event_ids": sorted({str(r["event_id"]) for r in chosen
                                          if r["timestamp"] < ts}, key=int),
        })
    events = [{
        "id": str(row["event_id"]), "timestamp": row["timestamp"],
        "source": row["source_host"], "destination": row["destination_host"],
        "account": row["source_user"], "protocol": row["authentication_type"],
        "outcome": {True: "success", False: "failure", None: "unknown"}[row["success"]],
        "origin": ORIGIN, "time_kind": TIME_KIND,
    } for row in sorted(sample.values(), key=lambda r: (r["timestamp"], r["event_id"]))]
    return {
        "schema": 1,
        "source": "Verified archived LANL flags and sampled observed authentication events",
        "events": events,
        "alerts": alerts,
        "provenance": {
            "run_id": provenance["run_id"],
            "test_parquet_sha256": _DATA_HASHES["test.parquet"],
            "threshold_semantics": provenance["threshold_semantics"],
            "sampling": "Bounded endpoint and branch observations within an hour of each flag, "
                        "not a complete timeline. Post-flag rows are investigative context, "
                        "not evidence used to make the earlier decision.",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    seed = build_replay(args.root)
    output = args.out or args.root / OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(seed, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    hosts = {e[k] for e in seed["events"] for k in ("source", "destination")}
    print(f"Packaged {len(seed['events'])} observations, {len(hosts)} hosts and "
          f"{len(seed['alerts'])} verified flags: {output}")


if __name__ == "__main__":
    main()
