"""Replay the pre-existing *project-generated* AuthChain seed-2027 future split.

This positive control is not an independent public capture. No attack
generator is executed. The reference uses the original author path_id and
path_order annotations, not a graph traversal of the telemetry.
"""
from __future__ import annotations

import csv
import hashlib
from collections import defaultdict
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "data/scenarios/authchain-v2/authchain.csv"
SHA256 = "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825"
FUTURE_START = 147600  # inclusive; no event occurs on the manifest boundary


def load() -> tuple[list[dict], list[dict]]:
    """Return (label-free telemetry, separate ordered path reference).

    Include every future event, retaining failed final attempts as such in the
    reference. A completed-path analysis must filter those references explicitly.
    Event identifiers are opaque join keys only, never model inputs; the fixture's
    original consecutive integer identifiers reflected generator build order.
    """
    if hashlib.sha256(FIXTURE.read_bytes()).hexdigest() != SHA256:
        raise ValueError("AuthChain positive-control source digest mismatch")
    replay: list[dict] = []
    reference: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    with FIXTURE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            t = int(row["timestamp"])
            if t < FUTURE_START:
                continue
            key = hashlib.sha256(("authchain-v2:event:" + row["event_id"]).encode()).hexdigest()
            src, dst = row["source_host"], row["destination_host"]
            success = {"0": False, "1": True}[row["success"]]
            replay.append(dict(event_id=key, timestamp=t, source_host=src, destination_host=dst,
                               authentication_type=row["authentication_type"], logon_type=row["logon_type"],
                               success=success))
            if row["path_id"]:
                hop = dict(source_host=src, destination_host=dst, start=t, end=t,
                           event_id=key, success=success)
                reference[row["path_id"]].append((int(row["path_order"]), hop))
    paths = []
    for pid, ordered in sorted(reference.items()):
        ordered.sort(key=lambda e: e[0])
        hops = [h for _, h in ordered]
        if [n for n, _ in ordered] != list(range(1, len(hops) + 1)) or any(
            a["destination_host"] != b["source_host"] or a["end"] >= b["start"]
            for a, b in zip(hops, hops[1:])
        ):
            raise ValueError(f"Noncontiguous path in fixed fixture: {pid}")
        paths.append(dict(path_id=pid, hops=hops))
    return sorted(replay, key=lambda e: (e["timestamp"], e["event_id"])), paths
