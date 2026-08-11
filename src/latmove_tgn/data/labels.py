"""Exact LANL red-team label attachment."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace

from latmove_tgn.contracts import AuthEvent
from latmove_tgn.data.lanl_parser import RedTeamKey


@dataclass(frozen=True, slots=True)
class LabelJoinReport:
    matched_keys: tuple[RedTeamKey, ...]
    unmatched_keys: tuple[RedTeamKey, ...]
    duplicate_matches: tuple[RedTeamKey, ...]


def event_key(event: AuthEvent) -> RedTeamKey:
    """Return the four-field key documented by LANL."""

    return (
        event.timestamp,
        event.source_user,
        event.source_host,
        event.destination_host,
    )


def attach_labels(
    events: Iterable[AuthEvent],
    redteam_keys: set[RedTeamKey],
) -> tuple[tuple[AuthEvent, ...], LabelJoinReport]:
    """Attach exact labels and fail when the join is not one-to-one."""

    materialized = tuple(events)
    counts = Counter(event_key(event) for event in materialized if event_key(event) in redteam_keys)
    unmatched = tuple(sorted(redteam_keys - set(counts)))
    duplicates = tuple(sorted(key for key, count in counts.items() if count > 1))
    if unmatched:
        raise ValueError(f"{len(unmatched)} red-team keys did not match authentication events")
    if duplicates:
        raise ValueError(f"{len(duplicates)} red-team keys matched more than one event")
    labelled = tuple(
        replace(event, label=int(event_key(event) in redteam_keys))
        for event in materialized
    )
    report = LabelJoinReport(
        matched_keys=tuple(sorted(counts)),
        unmatched_keys=(),
        duplicate_matches=(),
    )
    return labelled, report
