"""Streaming parsers for the official LANL authentication data."""

import csv
import gzip
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

from latmove_tgn.contracts import AuthEvent

RedTeamKey = tuple[int, str, str, str]


@contextmanager
def _open_text(path: Path) -> Iterator[TextIO]:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
            yield handle
    else:
        with path.open("r", encoding="utf-8", newline="") as handle:
            yield handle


def iter_auth_events(path: Path) -> Iterator[AuthEvent]:
    """Yield LANL logon events without loading the source file into memory."""

    event_id = 0
    with _open_text(path) as handle:
        for line_number, row in enumerate(csv.reader(handle), start=1):
            if len(row) != 9:
                raise ValueError(
                    f"{path}:{line_number} must contain exactly 9 fields; got {len(row)}"
                )
            try:
                timestamp = int(row[0])
            except ValueError as error:
                raise ValueError(
                    f"{path}:{line_number} has invalid timestamp {row[0]!r}"
                ) from error
            orientation = row[7].strip()
            if orientation != "LogOn":
                continue
            result = row[8].strip()
            if result not in {"Success", "Failure"}:
                raise ValueError(
                    f"{path}:{line_number} has invalid result {result!r}"
                )
            yield AuthEvent(
                event_id=event_id,
                timestamp=timestamp,
                source_user=row[1].strip(),
                source_host=row[3].strip(),
                destination_host=row[4].strip(),
                authentication_type=row[5].strip(),
                logon_type=row[6].strip(),
                success=result == "Success",
            )
            event_id += 1


def read_redteam_keys(path: Path) -> set[RedTeamKey]:
    """Read the complete, small LANL red-team key file."""

    keys: set[RedTeamKey] = set()
    with _open_text(path) as handle:
        for line_number, row in enumerate(csv.reader(handle), start=1):
            if len(row) != 4:
                raise ValueError(
                    f"{path}:{line_number} must contain exactly 4 fields; got {len(row)}"
                )
            try:
                timestamp = int(row[0])
            except ValueError as error:
                raise ValueError(
                    f"{path}:{line_number} has invalid timestamp {row[0]!r}"
                ) from error
            key = (timestamp, row[1].strip(), row[2].strip(), row[3].strip())
            if key in keys:
                raise ValueError(f"{path}:{line_number} duplicates red-team key {key!r}")
            keys.add(key)
    return keys
