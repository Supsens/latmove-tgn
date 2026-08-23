"""Inject a time-stamped multi-hop lateral movement chain onto existing hosts."""

from __future__ import annotations

import numpy as np

from src.data.schema import KIND_AUTH


def inject_lateral(
    names: np.ndarray,
    t_now: int,
    foothold: str | None = None,
    hops: int = 5,
    seed: int = 7,
) -> list[dict]:
    hosts = [str(x) for x in names.tolist()]
    if foothold is None:
        foothold = "C17693" if "C17693" in hosts else hosts[0]
    pool = [h for h in hosts if h != foothold]
    if len(pool) < hops:
        pool = hosts * hops
    rng = np.random.default_rng(seed)
    chain = [foothold] + [str(x) for x in rng.choice(pool, size=hops, replace=False)]
    events: list[dict] = []
    t = t_now + 30
    for i in range(len(chain) - 1):
        t += int(rng.integers(20, 90))
        events.append(
            {
                "t": t,
                "src": chain[i],
                "dst": chain[i + 1],
                "kind": KIND_AUTH,
                "feat": [float(KIND_AUTH), 0.0, 0.0, 0.0, 1.0, 0.0],
                "y": 1,
                "injected": True,
                "family": "synthetic_lateral_pth",
            }
        )
    return events
