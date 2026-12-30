"""Evaluate TGN and baselines; write metrics.csv and paper_numbers.md."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import load_slice
from src.detect.paths import path_recall, reconstruct_path
from src.detect.score import binary_metrics, choose_threshold
from src.models.baselines import GraphSAGE, build_norm_adj, edge_table
from src.models.tgn import TGN

RES = ROOT / "artifacts" / "lanl-slice"
CKPT = ROOT / "checkpoints"


def roc_pr(y: np.ndarray, s: np.ndarray) -> tuple[list, list, list, list]:
    order = np.argsort(-s)
    y = y[order]
    tp = np.cumsum(y == 1)
    fp = np.cumsum(y == 0)
    rec = tp / max((y == 1).sum(), 1)
    fpr = fp / max((y == 0).sum(), 1)
    prec = tp / np.maximum(tp + fp, 1)
    return fpr.tolist(), rec.tolist(), rec.tolist(), prec.tolist()


def score_tgn(data: dict) -> np.ndarray:
    blob = torch.load(CKPT / "tgn.pt", map_location="cpu", weights_only=False)
    model = TGN(n_nodes=blob["n_nodes"], feat_dim=blob["feat_dim"])
    model.load_state_dict(blob["state"])
    model.eval()
    model.reset_state()
    risk = np.zeros(len(data["t"]), dtype=np.float32)
    batch = 64
    for i in range(0, len(data["t"]), batch):
        sl = slice(i, i + batch)
        s = torch.as_tensor(data["src"][sl], dtype=torch.long)
        d = torch.as_tensor(data["dst"][sl], dtype=torch.long)
        t = torch.as_tensor(data["t"][sl], dtype=torch.float32)
        f = torch.as_tensor(data["feat"][sl], dtype=torch.float32)
        with torch.no_grad():
            out = model.score(s, d, t, f)
            model.observe(s, d, t, f)
        risk[sl] = out["risk"].numpy()
    return risk


def score_sage(data: dict) -> np.ndarray:
    blob = torch.load(CKPT / "sage.pt", map_location="cpu", weights_only=False)
    sage = GraphSAGE(blob["n_nodes"], blob["feat_dim"])
    sage.load_state_dict(blob["state"])
    sage.eval()
    tr = data["split"] == 0
    adj = build_norm_adj(blob["n_nodes"], data["src"][tr], data["dst"][tr])
    with torch.no_grad():
        h = sage.node_repr(adj)
        logit = sage.score(
            h,
            torch.as_tensor(data["src"], dtype=torch.long),
            torch.as_tensor(data["dst"], dtype=torch.long),
            torch.as_tensor(data["feat"], dtype=torch.float32),
        )
        return torch.sigmoid(logit).numpy()


def detection_delay(y: np.ndarray, pred: np.ndarray, t: np.ndarray) -> float:
    mal = np.where(y == 1)[0]
    if len(mal) == 0:
        return float("nan")
    first = int(mal[0])
    hits = np.where((pred == 1) & (np.arange(len(y)) >= first))[0]
    if len(hits) == 0:
        return float("nan")
    return float(t[hits[0]] - t[first])


def eval_model(name: str, scores: np.ndarray, data: dict, names: np.ndarray) -> dict:
    split = data["split"]
    y = data["y"]
    thr = choose_threshold(y[split == 1], scores[split == 1], max_fpr=0.05)
    pred = (scores >= thr).astype(np.int8)
    m = binary_metrics(y[split == 2], pred[split == 2])
    m["threshold"] = thr
    m["model"] = name
    m["detection_delay"] = detection_delay(y[split == 2], pred[split == 2], data["t"][split == 2])
    test_idx = np.where(split == 2)[0]
    seed = None
    local = np.where(y[split == 2] == 1)[0]
    if len(local):
        seed = int(test_idx[local[-1]])
    path = reconstruct_path(data["src"], data["dst"], data["t"], scores, names, thr, seed_event=seed)
    hop_idx = [h["index"] for h in path["hops"]]
    test_mal = set(test_idx[local].tolist()) if len(local) else set()
    m["path_recall"] = (len(test_mal.intersection(hop_idx)) / len(test_mal)) if test_mal else 0.0
    m["path_len"] = len(path["nodes"])
    return m


def main() -> int:
    data = load_slice()
    names = data["names"]
    X = edge_table(data["src"], data["dst"], data["t"], data["feat"])
    scores = {
        "TGN": score_tgn(data),
        "XGBoost": joblib.load(CKPT / "xgb.joblib").predict_risk(X),
        "IsolationForest": joblib.load(CKPT / "iforest.joblib").predict_risk(X),
        "GraphSAGE": score_sage(data),
    }
    rows = [eval_model(k, v, data, names) for k, v in scores.items()]
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "figures").mkdir(exist_ok=True)
    keys = ["model", "precision", "recall", "f1", "fpr", "detection_delay", "path_recall", "threshold", "tp", "fp", "fn", "tn"]
    with (RES / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})

    plt.figure(figsize=(6, 4.5))
    test = data["split"] == 2
    yte = data["y"][test]
    for name, s in scores.items():
        fpr, rec, _, _ = roc_pr(yte, s[test])
        plt.plot(fpr, rec, label=name, linewidth=1.4)
    plt.plot([0, 1], [0, 1], color="#888", linewidth=0.8, linestyle="--")
    plt.xlabel("False positive rate")
    plt.ylabel("Recall")
    plt.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(RES / "figures" / "roc.png", dpi=200)
    plt.close()

    lines = [
        "# Paper numbers (LANL slice)",
        "",
        "Temporal split on red-team-host subgraph. Threshold chosen on validation at FPR <= 0.05.",
        "",
        "| Model | F1 | FPR | Recall | Detection delay (s) | Path recall |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['model']} | {r['f1']:.3f} | {r['fpr']:.4f} | {r['recall']:.3f} | {r['detection_delay']} | {r['path_recall']:.3f} |"
        )
    lines += [
        "",
        "See `metrics.csv` and `figures/roc.png`. TGN uses node memory + time encoding; XGBoost is per-connection; Isolation Forest is unsupervised; GraphSAGE is a static snapshot.",
        "",
    ]
    (RES / "paper_numbers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    np.savez_compressed(RES / "tgn_test_scores.npz", risk=scores["TGN"], y=data["y"], split=data["split"])
    print("\n".join(lines), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
