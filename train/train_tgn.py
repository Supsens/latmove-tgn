"""Train compact TGN on the LANL slice and write a checkpoint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.optim import Adam

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import load_slice
from src.models.tgn import TGN

OUT_CKPT = ROOT / "checkpoints" / "tgn.pt"
OUT_HIST = ROOT / "artifacts" / "lanl-slice" / "tgn_history.json"


def run_epoch(model: TGN, data: dict, split_id: int, opt: torch.optim.Optimizer | None, batch: int, device: torch.device) -> dict:
    src = data["src"]
    dst = data["dst"]
    t = data["t"]
    feat = data["feat"]
    y = data["y"]
    split = data["split"]
    idx = np.where(split == split_id)[0]
    n_nodes = int(data["names"].shape[0])
    losses = []
    risks = []
    ys = []
    model.train(opt is not None)
    model.reset_state()
    # replay earlier splits so memory is warm
    warm = np.where(split < split_id)[0]
    with torch.no_grad():
        for i in range(0, len(warm), batch):
            sl = warm[i : i + batch]
            model.observe(
                torch.as_tensor(src[sl], device=device, dtype=torch.long),
                torch.as_tensor(dst[sl], device=device, dtype=torch.long),
                torch.as_tensor(t[sl], device=device, dtype=torch.float32),
                torch.as_tensor(feat[sl], device=device, dtype=torch.float32),
            )
    for i in range(0, len(idx), batch):
        sl = idx[i : i + batch]
        s = torch.as_tensor(src[sl], device=device, dtype=torch.long)
        d = torch.as_tensor(dst[sl], device=device, dtype=torch.long)
        tt = torch.as_tensor(t[sl], device=device, dtype=torch.float32)
        f = torch.as_tensor(feat[sl], device=device, dtype=torch.float32)
        yy = torch.as_tensor(y[sl], device=device, dtype=torch.float32)
        neg = torch.randint(0, n_nodes, d.shape, device=device)
        if opt is None:
            with torch.no_grad():
                out = model.score(s, d, tt, f)
                model.observe(s, d, tt, f)
            risks.append(out["risk"].cpu().numpy())
            ys.append(y[sl])
            continue
        opt.zero_grad(set_to_none=True)
        out = model.train_step(s, d, tt, f, yy, neg)
        out["loss"].backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        losses.append(float(out["loss"].item()))
        if (i // batch) % 400 == 0:
            print(f"  split={split_id} step={i}/{len(idx)}", flush=True)
        risks.append(out["risk"].detach().cpu().numpy())
        ys.append(y[sl])
    hist: dict = {}
    if losses:
        hist["loss"] = float(np.mean(losses))
    if risks:
        r = np.concatenate(risks)
        yy = np.concatenate(ys)
        hist["mal_mean_risk"] = float(r[yy == 1].mean()) if (yy == 1).any() else 0.0
        hist["ben_mean_risk"] = float(r[yy == 0].mean()) if (yy == 0).any() else 0.0
    return hist


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = p.parse_args()
    data = load_slice()
    n_nodes = int(data["names"].shape[0])
    feat_dim = int(data["feat"].shape[1])
    device = torch.device(args.device if args.device != "cuda" or torch.cuda.is_available() else "cpu")
    model = TGN(n_nodes=n_nodes, feat_dim=feat_dim).to(device)
    opt = Adam(model.parameters(), lr=1e-3)
    history = []
    for ep in range(1, args.epochs + 1):
        tr = run_epoch(model, data, 0, opt, args.batch, device)
        va = run_epoch(model, data, 1, None, args.batch, device)
        row = {"epoch": ep, "train": tr, "val": va}
        history.append(row)
        print(json.dumps(row), flush=True)
    OUT_CKPT.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state": model.state_dict(),
            "n_nodes": n_nodes,
            "feat_dim": feat_dim,
            "names": data["names"],
        },
        OUT_CKPT,
    )
    OUT_HIST.parent.mkdir(parents=True, exist_ok=True)
    OUT_HIST.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_CKPT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
