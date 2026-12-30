"""Passive event-pair identifiers and baseline feature layout shared by study and replay."""
from pathlib import Path

import numpy as np
from latmove_tgn.phase3 import candidates as c

ROOT = Path(__file__).resolve().parents[1]


def atomic_id(site, raw):
    return c.stable_hash((site, raw))


CHANNELS=("event_id","timestamp","source_host","destination_host","authentication_type","logon_type","success")


def features(edges, paths, rarity, history, temporal):
    pairs = np.array([p.indices for p in paths], dtype=int).reshape(-1,2)
    a,b = pairs.T
    t = np.array([e.observed_at for e in edges])
    r,h,g = (np.asarray(seq) for seq in (rarity,history,temporal))
    base = np.column_stack((np.log1p(t[b]-t[a]), r[a], r[b], h[a], h[b])).astype(np.float32)
    return base, np.column_stack((base,g[a],g[b])).astype(np.float32)


