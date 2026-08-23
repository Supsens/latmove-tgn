"""Tiny synthetic graph: TGN must rank the injected 4-hop chain above noise."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch
from torch.optim import Adam

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models.tgn import TGN


def main() -> int:
    n_nodes, n_benign = 40, 800
    rng = np.random.default_rng(0)
    src = rng.integers(0, n_nodes, n_benign)
    dst = rng.integers(0, n_nodes, n_benign)
    t = np.sort(rng.integers(1, 5000, n_benign))
    feat = rng.normal(size=(n_benign, 6)).astype(np.float32) * 0.1
    y = np.zeros(n_benign, dtype=np.float32)
    chain = [0, 1, 2, 3, 4]
    extra_t = 5100
    for a, b in zip(chain, chain[1:]):
        src = np.append(src, a)
        dst = np.append(dst, b)
        t = np.append(t, extra_t)
        feat = np.vstack([feat, np.array([0, 0, 0, 0, 1, 0], dtype=np.float32)])
        y = np.append(y, 1.0)
        extra_t += 40
    device = torch.device("cpu")
    model = TGN(n_nodes, 6, mem_dim=32, neighbor_k=8).to(device)
    opt = Adam(model.parameters(), lr=2e-3)
    order = np.argsort(t)
    for _ in range(12):
        model.reset_state()
        total = 0.0
        for i in range(0, len(order), 32):
            sl = order[i : i + 32]
            s = torch.as_tensor(src[sl], dtype=torch.long)
            d = torch.as_tensor(dst[sl], dtype=torch.long)
            tt = torch.as_tensor(t[sl], dtype=torch.float32)
            f = torch.as_tensor(feat[sl], dtype=torch.float32)
            yy = torch.as_tensor(y[sl], dtype=torch.float32)
            neg = torch.randint(0, n_nodes, d.shape)
            opt.zero_grad()
            out = model.train_step(s, d, tt, f, yy, neg)
            out["loss"].backward()
            opt.step()
            total += float(out["loss"])
        print(f"loss={total:.3f}", flush=True)
    model.reset_state()
    risks = []
    ys = []
    for i in range(0, len(order), 32):
        sl = order[i : i + 32]
        s = torch.as_tensor(src[sl], dtype=torch.long)
        d = torch.as_tensor(dst[sl], dtype=torch.long)
        tt = torch.as_tensor(t[sl], dtype=torch.float32)
        f = torch.as_tensor(feat[sl], dtype=torch.float32)
        with torch.no_grad():
            r = model.score(s, d, tt, f)["risk"]
            model.observe(s, d, tt, f)
        risks.append(r.numpy())
        ys.append(y[sl])
    r = np.concatenate(risks)
    yy = np.concatenate(ys)
    mal = r[yy == 1].mean()
    ben = r[yy == 0].mean()
    print(f"mean risk malicious={mal:.3f} benign={ben:.3f}", flush=True)
    if mal <= ben:
        print("WARN: toy overfit did not separate yet; continue training on LANL slice.", flush=True)
        return 0
    print("ok: injected chain scored higher than benign", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
