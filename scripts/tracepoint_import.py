"""Submit an explicit JSONL authentication-log export to the local Tracepoint console."""

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from http.client import HTTPConnection, HTTPException
from itertools import groupby
from pathlib import Path
from typing import Any


class InputError(ValueError):
    """The caller must correct a record before continuing."""


def records(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    required = {"event_id", "timestamp", "source", "destination", "account", "protocol", "outcome"}
    with path.open(encoding="utf-8-sig") as lines:
        for n, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                raise InputError(f"Invalid JSON on line {n}.") from None
            if (not isinstance(row, dict) or not required <= row.keys()
                    or row.keys() - required - {"logon_type"}
                    or type(row.get("timestamp")) is not int
                    or not 0 <= row["timestamp"] <= 253402300799
                    or any(not isinstance(row[k], str) or not row[k].strip()
                           or not row[k].isprintable() or len(row[k]) > 128
                           for k in row.keys() - {"timestamp"})
                    or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}", row["event_id"])
                    or row["outcome"] not in {"success", "failure", "unknown"}):
                raise InputError(f"Invalid authentication record on line {n}; check field schema.")
            yield n, row


def groups(path: Path) -> Iterator[list[tuple[int, dict[str, Any]]]]:
    """Preserve observed time: never split or jitter a group within the same second."""
    previous = -1
    for timestamp, items in groupby(records(path), lambda item: item[1]["timestamp"]):
        rows = []
        seen: set[str] = set()
        for line, event in items:
            if timestamp <= previous:
                raise InputError(f"Out-of-order timestamp on line {line}. Sort by original time.")
            if event["event_id"] in seen:
                raise InputError(f"Repeated event ID in the timestamp group on line {line}.")
            if len(rows) == 512:
                raise InputError(f"More than 512 events share a second at line {line}; "
                                 "this prototype cannot split that group safely.")
            seen.add(event["event_id"])
            rows.append((line, event))
        previous = timestamp
        yield rows


def run(path: Path, port: int, *, validate_only: bool) -> Counter:
    counts: Counter = Counter()
    # Two streaming passes: a locally malformed last row must not submit earlier rows.
    counts["validated"] = sum(len(group) for group in groups(path))
    if validate_only:
        return counts
    conn = HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        for group in groups(path):
            first_line, last_line = group[0][0], group[-1][0]
            body = json.dumps({"events": [r for _, r in group]}, ensure_ascii=False).encode("utf-8")
            conn.request("POST", "/api/ops/ingest/batch", body,
                         {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
            response = conn.getresponse()
            data = response.read()
            if not 200 <= response.status < 300:
                raise InputError(f"Server rejected lines {first_line}-{last_line} "
                                 f"(HTTP {response.status}). "
                                 "Already accepted IDs are safe to retry unchanged.")
            receipts = json.loads(data)["results"]
            if len(receipts) != len(group):
                raise InputError("Incomplete receipt from server; retry with the same IDs.")
            for receipt in receipts:
                if receipt["duplicate"]:
                    counts["duplicates"] += 1
                elif receipt["status"] == "quarantined":
                    counts["quarantined"] += 1
                elif not receipt["visible_in_workspace"]:
                    counts["journal_only"] += 1
                else:
                    counts["recorded"] += 1
                    if receipt["status"] == "unscored":
                        counts["unscored_visible"] += 1
                    counts["new_alerts"] += len(receipt["alert_ids"])
    finally:
        conn.close()
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="UTF-8 JSONL, one authentication per line.")
    parser.add_argument("--port", type=int, default=8025)
    parser.add_argument("--validate-only", action="store_true",
                        help="Verify the local file format without contacting the service.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid port")
    try:
        print(json.dumps(run(args.file, args.port, validate_only=args.validate_only)))
    except (OSError, ValueError, HTTPException) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
