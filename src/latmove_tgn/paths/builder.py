"""Bounded beam search for directionally connected temporal alert paths."""

import hashlib
from collections.abc import Callable, Sequence

from latmove_tgn.config import PathConfig
from latmove_tgn.contracts import AlertEdge, SuspiciousPath
from latmove_tgn.paths.scoring import (
    arithmetic_path_score,
    geometric_path_score,
    maximum_path_score,
)

ScoringFunction = Callable[[Sequence[float]], float]

SCORERS: dict[str, ScoringFunction] = {
    "geometric_mean": geometric_path_score,
    "arithmetic_mean": arithmetic_path_score,
    "maximum": maximum_path_score,
}


def _can_extend(
    path: tuple[AlertEdge, ...],
    following: AlertEdge,
    config: PathConfig,
) -> bool:
    last = path[-1]
    nodes = {path[0].source, *(edge.destination for edge in path)}
    return (
        following.source == last.destination
        and following.timestamp > last.timestamp
        and following.timestamp - last.timestamp <= config.max_gap_seconds
        and following.destination not in nodes
        and len(path) < config.max_hops
    )


def _score(path: tuple[AlertEdge, ...], scorer: ScoringFunction) -> float:
    return scorer(tuple(edge.score for edge in path))


def _is_contiguous_subpath(
    possible_subpath: tuple[str, ...],
    possible_extension: tuple[str, ...],
) -> bool:
    return len(possible_subpath) < len(possible_extension) and any(
        possible_extension[index : index + len(possible_subpath)]
        == possible_subpath
        for index in range(len(possible_extension) - len(possible_subpath) + 1)
    )


def build_paths(
    alerts: Sequence[AlertEdge],
    config: PathConfig,
    aggregation: str = "geometric_mean",
) -> list[SuspiciousPath]:
    """Return maximal, deduplicated suspicious paths within configured bounds."""

    if aggregation not in SCORERS:
        raise ValueError(f"unknown path aggregation {aggregation!r}")
    scorer = SCORERS[aggregation]
    ordered = tuple(
        sorted(
            (edge for edge in alerts if edge.score >= edge.threshold),
            key=lambda edge: (edge.timestamp, edge.event_id),
        )
    )
    frontier: list[tuple[AlertEdge, ...]] = [(edge,) for edge in ordered]
    all_candidates: list[tuple[AlertEdge, ...]] = list(frontier)
    for _depth in range(1, config.max_hops):
        extended = [
            (*path, following)
            for path in frontier
            for following in ordered
            if _can_extend(path, following, config)
        ]
        if not extended:
            break
        extended.sort(
            key=lambda path: (
                -_score(path, scorer),
                tuple(edge.event_id for edge in path),
            )
        )
        frontier = extended[: config.beam_width]
        all_candidates.extend(frontier)

    unique: dict[tuple[str, ...], tuple[AlertEdge, ...]] = {}
    for candidate in all_candidates:
        if config.min_hops <= len(candidate) <= config.max_hops:
            event_ids = tuple(edge.event_id for edge in candidate)
            unique[event_ids] = candidate
    maximal = {
        event_ids: path
        for event_ids, path in unique.items()
        if not any(
            _is_contiguous_subpath(event_ids, other_ids)
            for other_ids in unique
            if other_ids != event_ids
        )
    }
    paths = []
    for event_ids, edges in maximal.items():
        identifier = hashlib.sha256("|".join(event_ids).encode()).hexdigest()[:16]
        paths.append(
            SuspiciousPath(
                path_id=f"path-{identifier}",
                edges=edges,
                score=_score(edges, scorer),
                aggregation=aggregation,
            )
        )
    return sorted(
        paths,
        key=lambda path: (-path.score, path.event_ids),
    )
