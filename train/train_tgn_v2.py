"""Train the compact TGN on the real LANL slice and produce a v2 runtime checkpoint.

Differences from train_tgn.py (v1):
  * saves a *warm* checkpoint: after training, train+val events are replayed
    through `observe` so the saved node memory is exactly the state at the
    test boundary — the real-time console loads it and starts scoring live
    test traffic with zero warm-up cost;
  * stores the validation-fitted alert threshold inside the checkpoint;
  * writes test-split ranking metrics to results/metrics_v2.csv.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import average_precision_score, roc_auc_score
from torch.optim import Adam

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import load_slice
from src.detect.score import binary_metrics, choose_threshold
from src.models.tgn import TGN

OUT_CKPT = ROOT / "checkpoints" / "tgn_v2.pt"
OUT_HIST = ROOT / "results" / "tgn_history_v2.json"
OUT_METRICS = ROOT / "results" / "metrics_v2.csv"


def tensors(data, sl, device):
    return (
        torch.as_tensor(data["src"][sl], device=device, dtype=torch.long),
        torch.as_tensor(data["dst"][sl], device=device, dtype=torch.long),
        torch.as_tensor(data["t"][sl], device=device, dtype=torch.float32),
        torch.as_tensor(data["feat"][sl], device=device, dtype=torch.float32),
    )


def observe_split(model, data, idx, batch, device, tag=""):
    with torch.no_grad():
        for i in range(0, len(idx), batch):
            sl = idx[i : i + batch]
            model.observe(*tensors(data, sl, device))
            if tag and (i // batch) % 2000 == 0:
                print(f"  warm {tag} {i}/{len(idx)}", flush=True)


def score_split(model, data, idx, batch, device):
    risks, ys = [], []
    with torch.no_grad():
        for i in range(0, len(idx), batch):
            sl = idx[i : i + batch]
            s, d, tt, f = tensors(data, sl, device)
            out = model.score(s, d, tt, f)
            model.observe(s, d, tt, f)
            risks.append(out["risk"].cpu().numpy())
            ys.append(data["y"][sl])
    return np.concatenate(risks), np.concatenate(ys)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch", type=int, default=256)
    p.add_argument("--max-fpr", type=float, default=0.05)
    args = p.parse_args()
    device = torch.device("cpu")
    torch.set_num_threads(max(torch.get_num_threads(), 2))

    data = load_slice()
    n_nodes = int(data["names"].shape[0])
    feat_dim = int(data["feat"].shape[1])
    split = data["split"]
    y_all = data["y"]
    train_idx = np.where(split == 0)[0]
    val_idx = np.where(split == 1)[0]
    test_idx = np.where(split == 2)[0]
    print(
        f"nodes={n_nodes} events={len(y_all):,} train={len(train_idx):,} "
        f"val={len(val_idx):,} test={len(test_idx):,} "
        f"mal test={int(y_all[test_idx].sum())}",
        flush=True,
    )

    model = TGN(n_nodes=n_nodes, feat_dim=feat_dim).to(device)
    opt = Adam(model.parameters(), lr=1e-3)
    history = []
    t_start = time.time()

    for ep in range(1, args.epochs + 1):
        model.train()
        model.reset_state()
        losses = []
        for i in range(0, len(train_idx), args.batch):
            sl = train_idx[i : i + args.batch]
            s, d, tt, f = tensors(data, sl, device)
            yy = torch.as_tensor(y_all[sl], device=device, dtype=torch.float32)
            neg = torch.randint(0, n_nodes, d.shape, device=device)
            opt.zero_grad(set_to_none=True)
            out = model.train_step(s, d, tt, f, yy, neg)
            out["loss"].backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            losses.append(float(out["loss"].item()))
            if (i // args.batch) % 1000 == 0:
                el = time.time() - t_start
                print(f"  ep{ep} step {i}/{len(train_idx)} loss={np.mean(losses[-1000:]):.4f} {el:.0f}s", flush=True)
        history.append({"epoch": ep, "train_loss": float(np.mean(losses))})
        print(json.dumps(history[-1]), flush=True)

    # ----- validation: fit threshold -----
    model.eval()
    model.reset_state()
    observe_split(model, data, train_idx, args.batch, device, tag="train")
    val_risk, val_y = score_split(model, data, val_idx, args.batch, device)
    threshold = choose_threshold(val_y, val_risk, max_fpr=args.max_fpr)
    print(f"threshold={threshold:.4f} (val PR-AUC={average_precision_score(val_y, val_risk):.5f})", flush=True)

    # snapshot warm memory at the test boundary BEFORE scoring test
    warm_state = {k: v.clone() for k, v in model.state_dict().items()}

    # ----- test metrics -----
    test_risk, test_y = score_split(model, data, test_idx, args.batch, device)
    m = binary_metrics(test_y, (test_risk >= threshold).astype(int))
    pr_auc = float(average_precision_score(test_y, test_risk))
    roc_auc = float(roc_auc_score(test_y, test_risk))
    mal_t = data["t"][test_idx][test_y == 1]
    det_t = data["t"][test_idx][(test_y == 1) & (test_risk >= threshold)]
    delay = float(det_t.min() - mal_t.min()) if len(det_t) else float("nan")
    row = {
        "model": "TGN-v2",
        "precision": m["precision"],
        "recall": m["recall"],
        "f1": m["f1"],
        "fpr": m["fpr"],
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "detection_delay": delay,
        "threshold": threshold,
        "tp": m["tp"],
        "fp": m["fp"],
        "fn": m["fn"],
        "tn": m["tn"],
    }
    print(json.dumps(row, indent=2), flush=True)
    OUT_METRICS.parent.mkdir(parents=True, exist_ok=True)
    header = ",".join(row.keys())
    OUT_METRICS.write_text(header + "\n" + ",".join(str(v) for v in row.values()) + "\n", encoding="utf-8")

    # ----- save warm checkpoint -----
    OUT_CKPT.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state": warm_state,
            "n_nodes": n_nodes,
            "feat_dim": feat_dim,
            "threshold": float(threshold),
            "test_metrics": row,
            "trained_epochs": args.epochs,
        },
        OUT_CKPT,
    )
    OUT_HIST.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_CKPT} ({time.time() - t_start:.0f}s total)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
