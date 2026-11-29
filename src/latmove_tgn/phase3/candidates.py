"""Score- and truth-independent path proposals from passive replay observations."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from heapq import nsmallest
from itertools import groupby
import json
from math import isfinite
from typing import Sequence

SHIFT = 8 * 3600


def stable_hash(value) -> str:
    return sha256(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Edge:
    site: str
    event_id: str
    source: str
    target: str
    observed_at: int
    available_at: int
    kind: str = "auth_success"
    session: str | None = None
    account: str | None = None

    @property
    def eligible(self) -> bool:
        return self.kind in {"auth_success", "tcp_completed"} and self.source != self.target


@dataclass(frozen=True, slots=True)
class Policy:
    beam: int = 32
    max_gap: int = 24 * 3600
    max_hops: int = 6

    def __post_init__(self):
        if self.beam < 1 or self.max_gap < 1 or self.max_hops < 2:
            raise ValueError("Proposal policy must permit at least one continuation and two hops")


@dataclass(frozen=True, slots=True)
class Proposed:
    indices: tuple[int, ...]
    hosts: tuple[str, ...]
    candidate_id: str


@dataclass(slots=True)
class Inventory:
    paths: list[Proposed]
    attempted: dict[int, int]
    retained: dict[int, int]
    pruned: dict[int, int]


@dataclass(frozen=True, slots=True)
class Ranked:
    path: Proposed
    score: float
    shift_start: int
    rank: int
    reviewed: bool


@dataclass(slots=True)
class Ranking:
    ranked: list[Ranked]
    workload: list[dict]


def ordered(a: Edge, b: Edge) -> bool:
    return a.site == b.site and a.observed_at < b.observed_at and a.available_at < b.available_at


def _groups(edges: Sequence[Edge], hashes: Sequence[str]):
    return groupby(sorted(range(len(edges)), key=lambda i: (edges[i].available_at, hashes[i])),
                   key=lambda i: edges[i].available_at)


def _edge_hashes(edges: Sequence[Edge]) -> list[str]:
    keys = [stable_hash((e.site, e.event_id)) for e in edges]
    if len(set(keys)) != len(keys):
        raise ValueError("Repeated site-scoped event ID; normalize/deduplicate before proposal")
    return keys


def _linked(a: Edge, b: Edge) -> bool:
    return bool((a.session and a.session == b.session) or (a.account and a.account == b.account))


def propose(edges: Sequence[Edge], policy: Policy = Policy()) -> Inventory:
    """Return every retained 2+ hop proposal; future groups cannot alter prior proposals.

    Index the retained prefixes by site, ending host and observation-time bucket.
    Length-specific beams are keyed to an ending **event**, not all observations for a host.
    """
    hashes = _edge_hashes(edges)
    observed = [x.observed_at for x in edges]
    attempts = dict.fromkeys(range(2, policy.max_hops + 1), 0)
    retained = attempts.copy()
    ending = defaultdict(list)
    paths = []
    for _, group in _groups(edges, hashes):
        for i in group:
            edge = edges[i]
            if not edge.eligible:
                continue
            block = edge.observed_at // policy.max_gap
            prev_blocks = (ending.get((edge.site, edge.source, block - 1), ()),
                           ending.get((edge.site, edge.source, block), ()))
            by_length = defaultdict(list)
            for prev_block in prev_blocks:
                for j, prev in prev_block:
                    t = observed[j]
                    if not 0 < edge.observed_at - t <= policy.max_gap or not ordered(edges[j], edge):
                        continue
                    linked = _linked(edges[j], edge)
                    for indices, hosts, links, ids in prev:
                        if edge.target not in hosts:
                            by_length[len(indices) + 1].append(
                                (-links - linked, edge.observed_at - observed[indices[0]], ids, indices, hosts))
            frontier = [((i,), (edge.source, edge.target), 0, (hashes[i],))]
            for length, choices in sorted(by_length.items()):
                attempts[length] += len(choices)
                for neg_links, _, ids, indices, hosts in nsmallest(policy.beam, choices):
                    seq, route, key = (*indices, i), (*hosts, edge.target), (*ids, hashes[i])
                    retained[length] += 1
                    paths.append(Proposed(seq, route, stable_hash(key)))
                    if length < policy.max_hops:
                        frontier.append((seq, route, -neg_links, key))
            ending[edge.site, edge.target, block].append((i, frontier))
    return Inventory(paths, attempts, retained, {k: attempts[k] - retained[k] for k in attempts})


def rarity_scores(edges: Sequence[Edge]) -> list[float]:
    """Count earlier eligible events on directed pairs; ignore all tied updates."""
    counts = Counter()
    scores = [0.0] * len(edges)
    for _, group in _groups(edges, _edge_hashes(edges)):
        accepted = [i for i in group if edges[i].eligible]
        keys = [(edges[i].site, edges[i].source, edges[i].target) for i in accepted]
        for i, key in zip(accepted, keys):
            scores[i] = 1 / (1 + counts[key])
        counts.update(keys)
    return scores


def rank_candidates(edges: Sequence[Edge], paths: Sequence[Proposed], scores: Sequence[float],
                    shift_starts: Sequence[int], budget: int = 5) -> Ranking:
    """Rank one site's unique ordered routes per retrospective review shift."""
    if len(paths) != len(scores) or not all(map(isfinite, scores)):
        raise ValueError("Expected one finite score for every proposal")
    if budget < 0 or len(set(shift_starts)) != len(shift_starts) or any(s % SHIFT for s in shift_starts):
        raise ValueError("Expected unique eight-hour-aligned review shifts and a nonnegative budget")
    allowed = set(shift_starts)
    if len({e.site for e in edges}) > 1:
        raise ValueError("Rank each site's analyst shifts independently")
    unique = defaultdict(dict)
    raw = Counter()
    for p, score in zip(paths, scores):
        shift = edges[p.indices[-1]].available_at // SHIFT * SHIFT
        if shift not in allowed:
            raise ValueError("Proposal ending outside registered review shifts")
        raw[shift] += 1
        key = (-float(score), p.candidate_id)
        incumbent = unique[shift].get(p.hosts)
        if incumbent is None or key < incumbent[0]:
            unique[shift][p.hosts] = (key, p)
    ranked, workload = [], []
    for shift in sorted(shift_starts):
        rows = sorted(unique[shift].values())
        take = min(budget, len(rows))
        cut = rows[take - 1][0][0] if take else None
        workload.append({"shift_start": shift, "candidate_paths": raw[shift], "ranked_routes": len(rows),
                         "reviews": take, "boundary_score": -cut if cut is not None else None,
                         "boundary_ties": sum(k[0] == cut for k, _ in rows),
                         "reviewed_at_boundary": sum(k[0] == cut for k, _ in rows[:take])})
        ranked.extend(Ranked(path, -key[0], shift, rank, rank <= take)
                      for rank, (key, path) in enumerate(rows, 1))
    return Ranking(ranked, workload)


def rank_paths(edges: Sequence[Edge], paths: Sequence[Proposed], event_scores: Sequence[float],
               shift_starts: Sequence[int], budget: int = 5) -> Ranking:
    """Bottleneck aggregation for frozen event probabilities or rule scores."""
    if len(edges) != len(event_scores) or not all(map(isfinite, event_scores)):
        raise ValueError("Expected one finite score for every replay observation")
    return rank_candidates(edges, paths, [min(event_scores[i] for i in p.indices) for p in paths],
                           shift_starts, budget)
