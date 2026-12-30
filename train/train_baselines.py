"""Train XGBoost, Isolation Forest, and GraphSAGE on the same slice."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import torch
from torch.optim import Adam

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import load_slice
from src.models.baselines import GraphSAGE, build_norm_adj, edge_table, train_iforest, train_xgb

CKPT = ROOT / "checkpoints"


def main() -> int:
    data = load_slice()
    X = edge_table(data["src"], data["dst"], data["t"], data["feat"])
    y = data["y"].astype(np.int32)
    split = data["split"]
    tr, va = split == 0, split == 1
    xgb = train_xgb(X[tr], y[tr])
    iso = train_iforest(X[tr][y[tr] == 0] if (y[tr] == 0).any() else X[tr])
    CKPT.mkdir(parents=True, exist_ok=True)
    joblib.dump(xgb, CKPT / "xgb.joblib")
    joblib.dump(iso, CKPT / "iforest.joblib")

    n_nodes = int(data["names"].shape[0])
    device = torch.device("cpu")
    sage = GraphSAGE(n_nodes, int(data["feat"].shape[1])).to(device)
    adj = build_norm_adj(n_nodes, data["src"][tr], data["dst"][tr]).to(device)
    opt = Adam(sage.parameters(), lr=1e-3)
    src = torch.as_tensor(data["src"][tr], dtype=torch.long)
    dst = torch.as_tensor(data["dst"][tr], dtype=torch.long)
    feat = torch.as_tensor(data["feat"][tr], dtype=torch.float32)
    yy = torch.as_tensor(y[tr], dtype=torch.float32)
    pos_w = torch.where(yy > 0, torch.full_like(yy, 12.0), torch.ones_like(yy))
    sage.train()
    for ep in range(8):
        opt.zero_grad(set_to_none=True)
        h = sage.node_repr(adj)
        logit = sage.score(h, src, dst, feat)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logit, yy, weight=pos_w)
        loss.backward()
        opt.step()
        print(f"sage epoch {ep+1} loss={loss.item():.4f}", flush=True)
    torch.save({"state": sage.state_dict(), "n_nodes": n_nodes, "feat_dim": int(data["feat"].shape[1])}, CKPT / "sage.pt")
    meta = {"xgb": str(CKPT / "xgb.joblib"), "iforest": str(CKPT / "iforest.joblib"), "sage": str(CKPT / "sage.pt")}
    (CKPT / "baselines.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("baselines saved", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
