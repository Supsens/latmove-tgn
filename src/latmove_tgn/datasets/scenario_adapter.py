"""Adapter for controlled path- and technique-labelled scenarios."""

import csv
import hashlib
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from latmove_tgn.contracts import GroundTruthPath

REQUIRED_COLUMNS = (
    "event_id",
    "scenario_id",
    "technique",
    "timestamp",
    "source_user",
    "source_host",
    "destination_host",
    "authentication_type",
    "logon_type",
    "success",
    "is_malicious",
    "path_id",
    "path_order",
)


@dataclass(frozen=True, slots=True)
class ScenarioEvent:
    event_id: str
    scenario_id: str
    technique: str
    timestamp: int
    source_user: str
    source_host: str
    destination_host: str
    authentication_type: str
    logon_type: str
    success: bool
    is_malicious: bool
    path_id: str | None
    path_order: int | None


@dataclass(frozen=True, slots=True)
class ScenarioSplit:
    train: tuple[ScenarioEvent, ...]
    validation: tuple[ScenarioEvent, ...]
    test: tuple[ScenarioEvent, ...]


class ScenarioAdapter:
    def __init__(self, path: Path) -> None:
        self.path = path

    def events(self) -> tuple[ScenarioEvent, ...]:
        rows = []
        with self.path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != REQUIRED_COLUMNS:
                raise ValueError("controlled scenario CSV columns do not match contract")
            for line_number, row in enumerate(reader, start=2):
                try:
                    timestamp = int(row["timestamp"])
                    success = bool(int(row["success"]))
                    malicious = bool(int(row["is_malicious"]))
                    path_order = int(row["path_order"]) if row["path_order"] else None
                except ValueError as error:
                    raise ValueError(
                        f"{self.path}:{line_number} contains an invalid number"
                    ) from error
                path_id = row["path_id"] or None
                if malicious and (path_id is None or path_order is None):
                    raise ValueError(
                        f"{self.path}:{line_number} malicious event lacks path labels"
                    )
                if not malicious and (path_id is not None or path_order is not None):
                    raise ValueError(
                        f"{self.path}:{line_number} benign event has path labels"
                    )
                rows.append(
                    ScenarioEvent(
                        event_id=row["event_id"],
                        scenario_id=row["scenario_id"],
                        technique=row["technique"],
                        timestamp=timestamp,
                        source_user=row["source_user"],
                        source_host=row["source_host"],
                        destination_host=row["destination_host"],
                        authentication_type=row["authentication_type"],
                        logon_type=row["logon_type"],
                        success=success,
                        is_malicious=malicious,
                        path_id=path_id,
                        path_order=path_order,
                    )
                )
        return tuple(sorted(rows, key=lambda event: (event.timestamp, event.event_id)))

    def ground_truth_paths(self) -> tuple[GroundTruthPath, ...]:
        grouped: dict[str, list[ScenarioEvent]] = defaultdict(list)
        for event in self.events():
            if event.path_id is not None:
                grouped[event.path_id].append(event)
        paths = []
        for path_id, rows in sorted(grouped.items()):
            ordered = sorted(rows, key=lambda event: event.path_order or 0)
            orders = [event.path_order for event in ordered]
            if orders != list(range(1, len(ordered) + 1)):
                raise ValueError(f"{path_id} path_order must be contiguous from 1")
            for current, following in pairwise(ordered):
                if (
                    current.destination_host != following.source_host
                    or current.timestamp >= following.timestamp
                ):
                    raise ValueError(f"{path_id} is not connected and chronological")
            paths.append(
                GroundTruthPath(
                    path_id=path_id,
                    scenario_id=ordered[0].scenario_id,
                    technique=ordered[0].technique,
                    event_ids=tuple(event.event_id for event in ordered),
                    start_time=ordered[0].timestamp,
                )
            )
        return tuple(paths)


def _benign_bucket(scenario_id: str) -> str:
    value = int(hashlib.sha256(scenario_id.encode()).hexdigest()[:8], 16) % 10
    if value < 6:
        return "train"
    if value < 8:
        return "validation"
    return "test"


def leave_one_technique_out(
    events: tuple[ScenarioEvent, ...],
    held_out_technique: str,
) -> ScenarioSplit:
    """Hold an entire technique and every scenario containing it in test."""

    grouped: dict[str, list[ScenarioEvent]] = defaultdict(list)
    for event in events:
        grouped[event.scenario_id].append(event)
    known_attack_scenarios = sorted(
        scenario_id
        for scenario_id, rows in grouped.items()
        if rows[0].is_malicious and rows[0].technique != held_out_technique
    )
    assignment = {
        scenario_id: ("train" if index % 2 == 0 else "validation")
        for index, scenario_id in enumerate(known_attack_scenarios)
    }
    partitions: dict[str, list[ScenarioEvent]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    for scenario_id, rows in grouped.items():
        first = rows[0]
        if first.technique == held_out_technique:
            split = "test"
        elif not first.is_malicious:
            split = _benign_bucket(scenario_id)
        else:
            split = assignment[scenario_id]
        partitions[split].extend(rows)
    for rows in partitions.values():
        rows.sort(key=lambda event: (event.timestamp, event.event_id))
    return ScenarioSplit(
        train=tuple(partitions["train"]),
        validation=tuple(partitions["validation"]),
        test=tuple(partitions["test"]),
    )


def temporal_leave_one_technique_out(
    events: tuple[ScenarioEvent, ...],
    held_out_technique: str,
    *,
    train_end: int,
    validation_end: int,
    known_techniques: tuple[str, ...],
) -> ScenarioSplit:
    """Hold one technique to the future test horizon and split by time.

    Known-technique and benign events are assigned chronologically. Every
    held-out-technique event must fall at or after ``validation_end`` so the
    resulting partitions stay ordered for causal score-before-observe replay.
    """

    known = set(known_techniques)
    partitions: dict[str, list[ScenarioEvent]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    for event in events:
        if event.is_malicious:
            if event.technique == held_out_technique:
                if event.timestamp < validation_end:
                    raise ValueError(
                        "held-out technique events must fall after validation_end"
                    )
                partitions["test"].append(event)
                continue
            if event.technique not in known:
                continue
        if event.timestamp < train_end:
            split = "train"
        elif event.timestamp < validation_end:
            split = "validation"
        else:
            split = "test"
        partitions[split].append(event)
    for rows in partitions.values():
        rows.sort(key=lambda event: (event.timestamp, event.event_id))
    return ScenarioSplit(
        train=tuple(partitions["train"]),
        validation=tuple(partitions["validation"]),
        test=tuple(partitions["test"]),
    )
