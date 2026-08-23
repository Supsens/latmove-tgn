"""Time-respecting path reconstruction over high-risk edges."""

from __future__ import annotations

from collections import defaultdict, deque

import numpy as np


def reconstruct_path(
    src: np.ndarray,
    dst: np.ndarray,
    t: np.ndarray,
    risk: np.ndarray,
    names: np.ndarray,
    threshold: float,
    seed_event: int | None = None,
    window: int = 3600,
    max_hops: int = 6,
) -> dict:
    idx = np.where(risk >= threshold)[0]
    if seed_event is not None and seed_event not in idx:
        idx = np.unique(np.append(idx, seed_event))
    if len(idx) == 0:
        return {"nodes": [], "hops": [], "delay": None}

    if seed_event is None:
        seed_event = int(idx[np.argmax(risk[idx])])
    t0 = int(t[seed_event])
    in_win = [int(i) for i in idx if abs(int(t[i]) - t0) <= window]
    if seed_event not in in_win:
        in_win.append(seed_event)

    fwd: dict[int, list[int]] = defaultdict(list)
    back: dict[int, list[int]] = defaultdict(list)
    for i in in_win:
        fwd[int(src[i])].append(i)
        back[int(dst[i])].append(i)
    for k in fwd:
        fwd[k].sort(key=lambda i: (int(t[i]), -float(risk[i])))
    for k in back:
        back[k].sort(key=lambda i: (int(t[i]), -float(risk[i])))

    start = int(src[seed_event])
    goal_side = int(dst[seed_event])

    def walk(forward: bool) -> list[int]:
        hops: list[int] = [seed_event]
        used = {seed_event}
        node = goal_side if forward else start
        last_t = t0
        for _ in range(max_hops - 1):
            cand = fwd[node] if forward else back[node]
            nxt = None
            for i in cand:
                if i in used:
                    continue
                ti = int(t[i])
                if forward and ti < last_t:
                    continue
                if (not forward) and ti > last_t:
                    continue
                nxt = i
                break
            if nxt is None:
                break
            hops.append(nxt)
            used.add(nxt)
            node = int(dst[nxt]) if forward else int(src[nxt])
            last_t = int(t[nxt])
        return hops

    hops = list(reversed(walk(False)))[:-1] + walk(True)
    # unique preserve order
    seen = set()
    ordered: list[int] = []
    for h in hops:
        if h not in seen:
            seen.add(h)
            ordered.append(h)
    ordered.sort(key=lambda i: int(t[i]))
    nodes: list[str] = []
    hop_rows: list[dict] = []
    for i in ordered:
        s, d = str(names[int(src[i])]), str(names[int(dst[i])])
        if not nodes:
            nodes.append(s)
        if nodes[-1] != s:
            nodes.append(s)
        nodes.append(d)
        hop_rows.append(
            {
                "t": int(t[i]),
                "src": s,
                "dst": d,
                "risk": float(risk[i]),
                "index": int(i),
            }
        )
    # collapse consecutive duplicates
    compact: list[str] = []
    for n in nodes:
        if not compact or compact[-1] != n:
            compact.append(n)
    first_mal_t = int(t[ordered[0]]) if ordered else t0
    delay = max(0, t0 - first_mal_t) if ordered else 0
    return {"nodes": compact, "hops": hop_rows, "delay": delay, "seed": seed_event}


def path_recall(y: np.ndarray, hop_indices: list[int]) -> float:
    mal = set(np.where(y == 1)[0].tolist())
    if not mal:
        return 0.0
    hit = len(mal.intersection(hop_indices))
    return hit / len(mal)
