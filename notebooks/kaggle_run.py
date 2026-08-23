"""
Kaggle run: real LANL auth + flows + redteam -> TGN vs 3 baselines.

Usage on Kaggle (GPU):
  1. New notebook, GPU T4, Internet on.
  2. Add dataset containing auth.txt.gz, flows.txt.gz, redteam.txt.gz
     (or upload this repo + those files).
  3. Copy this file into the notebook or:
       %run /kaggle/input/<your-code-dataset>/notebooks/kaggle_run.py
     or upload it as data and:
       !python /kaggle/input/.../kaggle_run.py
  4. Download /kaggle/working/results and /kaggle/working/checkpoints.

This slice keeps red-team matches plus uniformly sampled benign across the
whole time range (reservoir), so later attacks still have surrounding traffic.
Baseline features are edge fields + per-host idle time, not global file gaps.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
from torch.optim import Adam
from xgboost import XGBClassifier

KIND_AUTH, KIND_FLOW, FEAT_DIM = 0, 1, 6
MAX_TIME = 2_600_000
AUTH_CAP, FLOW_CAP = 400_000, 150_000
EPOCHS, BATCH, MEM_DIM = 4, 256, 64


def find_raw() -> Path:
    explicit = [
        Path("/kaggle/input/datasets/supsen/lanl-cyber1"),
        Path("/kaggle/input/lanl-cyber1"),
        Path("/kaggle/input/supsen/lanl-cyber1"),
        Path("data/raw"),
    ]
    for folder in explicit:
        if folder.exists() and resolve_member(folder, "auth") and resolve_member(folder, "redteam"):
            print("raw dir:", folder, flush=True)
            return folder
    roots = [Path("/kaggle/input"), Path("/kaggle/working"), Path(".")]
    for root in roots:
        if not root.exists():
            continue
        for p in list(root.rglob("redteam.txt")) + list(root.rglob("redteam.txt.gz")):
            parent = p.parent
            if resolve_member(parent, "auth") and resolve_member(parent, "redteam"):
                print("raw dir:", parent, flush=True)
                return parent
    raise FileNotFoundError(
        "Need auth.txt[.gz] + redteam.txt[.gz] under /kaggle/input (lanl-cyber1)."
    )


def resolve_member(folder: Path, stem: str) -> Path | None:
    for name in (f"{stem}.txt.gz", f"{stem}.txt"):
        p = folder / name
        if p.exists():
            return p
    return None


def gz(path: Path):
    if path.suffix == ".gz" or path.name.endswith(".txt.gz"):
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open("rt", encoding="utf-8", errors="replace")


RAW = None
OUT = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("kaggle_out")
CKPT = OUT / "checkpoints"
RES = OUT / "results"


class TimeEncode(nn.Module):
    def __init__(self, dim: int) -> None:
        super().__init__()
        self.register_buffer("w", 1.0 / (10.0 ** torch.linspace(0, 9, dim)))

    def forward(self, t: torch.Tensor) -> torch.Tensor:
        return torch.cos(t.clamp(min=0).unsqueeze(-1) * self.w)


class TGN(nn.Module):
    def __init__(self, n_nodes: int, feat_dim: int, mem_dim: int = MEM_DIM, time_dim: int = 16) -> None:
        super().__init__()
        self.n_nodes, self.mem_dim = n_nodes, mem_dim
        self.time_enc = TimeEncode(time_dim)
        self.msg_mlp = nn.Sequential(
            nn.Linear(mem_dim * 2 + time_dim + feat_dim, mem_dim), nn.ReLU(), nn.Linear(mem_dim, mem_dim)
        )
        self.cell = nn.GRUCell(mem_dim, mem_dim)
        self.embed_mlp = nn.Sequential(nn.Linear(mem_dim * 2, mem_dim), nn.ReLU())
        hid = mem_dim * 2 + time_dim + feat_dim
        self.edge_head = nn.Sequential(nn.Linear(hid, 64), nn.ReLU(), nn.Dropout(0.1), nn.Linear(64, 1))
        self.mal_head = nn.Sequential(nn.Linear(hid, 64), nn.ReLU(), nn.Dropout(0.1), nn.Linear(64, 1))
        self.register_buffer("memory", torch.zeros(n_nodes, mem_dim))
        self.register_buffer("last_t", torch.zeros(n_nodes))
        self.register_buffer("last_nbr", torch.zeros(n_nodes, dtype=torch.long))

    def reset_state(self) -> None:
        self.memory.zero_()
        self.last_t.zero_()
        self.last_nbr.zero_()

    def _embed(self, nodes: torch.Tensor) -> torch.Tensor:
        return self.embed_mlp(torch.cat([self.memory[nodes], self.memory[self.last_nbr[nodes]]], dim=-1))

    def _rep(self, src, dst, t, feat):
        dt = self.time_enc((t - torch.minimum(self.last_t[src], self.last_t[dst])).clamp(min=0))
        return torch.cat([self._embed(src), self._embed(dst), dt, feat], dim=-1)

    def score(self, src, dst, t, feat):
        rep = self._rep(src, dst, t, feat)
        real = self.edge_head(rep).squeeze(-1)
        mal = self.mal_head(rep).squeeze(-1)
        risk = 0.45 * (1 - torch.sigmoid(real)) + 0.55 * torch.sigmoid(mal)
        return {"real_logit": real, "mal_logit": mal, "risk": risk}

    def _update(self, src, dst, t, feat):
        dt_s = self.time_enc((t - self.last_t[src]).clamp(min=0))
        dt_d = self.time_enc((t - self.last_t[dst]).clamp(min=0))
        msg_s = self.msg_mlp(torch.cat([self.memory[src], self.memory[dst], dt_s, feat], dim=-1))
        msg_d = self.msg_mlp(torch.cat([self.memory[dst], self.memory[src], dt_d, feat], dim=-1))
        mem = self.memory.clone()
        last = self.last_t.clone()
        nbr = self.last_nbr.clone()
        mem[src] = self.cell(msg_s, self.memory[src])
        mem[dst] = self.cell(msg_d, self.memory[dst])
        last[src] = torch.maximum(last[src], t)
        last[dst] = torch.maximum(last[dst], t)
        nbr[src] = dst
        nbr[dst] = src
        self.memory.copy_(mem)
        self.last_t.copy_(last)
        self.last_nbr.copy_(nbr)

    @torch.no_grad()
    def observe(self, src, dst, t, feat):
        self._update(src, dst, t, feat)

    def train_step(self, src, dst, t, feat, y, neg_dst):
        pos, neg = self.score(src, dst, t, feat), self.score(src, neg_dst, t, feat)
        lp = F.binary_cross_entropy_with_logits(
            torch.cat([pos["real_logit"], neg["real_logit"]]),
            torch.cat([torch.ones_like(pos["real_logit"]), torch.zeros_like(neg["real_logit"])]),
        )
        w = torch.where(y > 0, torch.full_like(y, 12.0), torch.ones_like(y))
        mal = F.binary_cross_entropy_with_logits(pos["mal_logit"], y, weight=w)
        loss = lp + mal
        with torch.no_grad():
            self._update(src, dst, t, feat)
        return loss, pos["risk"]


class GraphSAGE(nn.Module):
    def __init__(self, n_nodes, feat_dim, hid=64):
        super().__init__()
        self.emb = nn.Embedding(n_nodes, hid)
        self.w1 = nn.Linear(hid * 2, hid)
        self.w2 = nn.Linear(hid * 2, hid)
        self.head = nn.Sequential(nn.Linear(hid * 2 + feat_dim, 64), nn.ReLU(), nn.Linear(64, 1))

    def node_repr(self, adj):
        h0 = self.emb.weight
        h1 = F.relu(self.w1(torch.cat([h0, adj @ h0], dim=-1)))
        return F.relu(self.w2(torch.cat([h1, adj @ h1], dim=-1)))

    def score(self, h, src, dst, feat):
        return self.head(torch.cat([h[src], h[dst], feat], dim=-1)).squeeze(-1)


def load_redteam(path: Path):
    keys, hosts, times = set(), set(), []
    with gz(path) as f:
        for line in f:
            p = line.strip().split(",")
            if len(p) < 4:
                continue
            t, src, dst = int(p[0]), p[2], p[3]
            keys.add((t, src, dst))
            hosts.update((src, dst))
            times.append(t)
    return keys, hosts, sorted(set(times))


def in_window(t, times, w=10800):
    import bisect

    i = bisect.bisect_left(times, t)
    for j in (i - 1, i):
        if 0 <= j < len(times) and abs(times[j] - t) <= w:
            return True
    return False


def auth_feat(outcome: str):
    return [float(KIND_AUTH), 0.0, 0.0, 0.0, 1.0 if outcome.lower().startswith("success") else 0.0, 0.0]


def flow_feat(duration, proto, nbytes, dport):
    def num(x, default=0.0):
        try:
            return float(x)
        except ValueError:
            return default

    port = dport[1:] if dport.startswith("N") else dport
    well = 1.0 if num(port) in {80, 443, 22, 53, 445, 139, 3389, 88} else 0.0
    return [float(KIND_FLOW), math.log1p(max(num(nbytes), 0)), math.log1p(max(num(duration), 0)), num(proto) / 256.0, 1.0, well]


def reservoir_keep(n_kept, cap, rng) -> bool:
    if n_kept < cap:
        return True
    return rng.random() < cap / (n_kept + 1)


def stream_auth(path, red_keys, focus, red_times, min_t, max_t, cap, rng):
    ts, srcs, dsts, feats, ys = [], [], [], [], []
    n_read = n_ben = 0
    with gz(path) as f:
        for line in f:
            n_read += 1
            if n_read % 5_000_000 == 0:
                print(f"  auth {n_read:,} kept {len(ts):,} mal={sum(ys):,}", flush=True)
            p = line.rstrip("\n").split(",")
            if len(p) < 9:
                continue
            try:
                t = int(p[0])
            except ValueError:
                continue
            if t < min_t:
                continue
            if t > max_t:
                break
            src, dst = p[3], p[4]
            if src == dst or (src not in focus and dst not in focus):
                continue
            y = 1 if (t, src, dst) in red_keys else 0
            if y == 0:
                near = in_window(t, red_times)
                stride = 6 if near else 90
                if hash((t, src, dst)) % stride != 0:
                    continue
                if not reservoir_keep(n_ben, cap, rng):
                    continue
                n_ben += 1
            ts.append(t)
            srcs.append(src)
            dsts.append(dst)
            feats.append(auth_feat(p[8]))
            ys.append(y)
    print(f"  auth done scanned={n_read:,} kept={len(ts):,} mal={sum(ys):,}", flush=True)
    return ts, srcs, dsts, feats, ys


def stream_flows(path, focus, red_times, min_t, max_t, cap, rng):
    ts, srcs, dsts, feats, ys = [], [], [], [], []
    if not path.exists() or cap <= 0:
        return ts, srcs, dsts, feats, ys
    n_read = 0
    with gz(path) as f:
        for line in f:
            n_read += 1
            if n_read % 5_000_000 == 0:
                print(f"  flows {n_read:,} kept {len(ts):,}", flush=True)
            p = line.rstrip("\n").split(",")
            if len(p) < 9:
                continue
            try:
                t = int(p[0])
            except ValueError:
                continue
            if t < min_t:
                continue
            if t > max_t:
                break
            src, dst = p[2], p[4]
            if src == dst or (src not in focus and dst not in focus):
                continue
            stride = 5 if in_window(t, red_times) else 70
            if hash((t, src, dst)) % stride != 0:
                continue
            if not reservoir_keep(len(ts), cap, rng):
                # replace a random kept flow so late times remain
                j = int(rng.integers(0, len(ts)))
                ts[j], srcs[j], dsts[j] = t, src, dst
                feats[j], ys[j] = flow_feat(p[1], p[6], p[8], p[5]), 0
                continue
            ts.append(t)
            srcs.append(src)
            dsts.append(dst)
            feats.append(flow_feat(p[1], p[6], p[8], p[5]))
            ys.append(0)
    print(f"  flows done scanned={n_read:,} kept={len(ts):,}", flush=True)
    return ts, srcs, dsts, feats, ys


def build_slice(raw: Path) -> dict:
    red_path = resolve_member(raw, "redteam")
    auth_path = resolve_member(raw, "auth")
    flow_path = resolve_member(raw, "flows")
    if red_path is None or auth_path is None:
        raise FileNotFoundError(raw)
    keys, focus, red_times = load_redteam(red_path)
    min_t = max(1, min(red_times) - 86400)
    print(f"redteam keys={len(keys)} hosts={len(focus)} min_t={min_t}", flush=True)
    print(f"using auth={auth_path.name} flows={flow_path.name if flow_path else None}", flush=True)
    rng = np.random.default_rng(0)
    a = stream_auth(auth_path, keys, focus, red_times, min_t, MAX_TIME, AUTH_CAP, rng)
    if flow_path is None:
        f = ([], [], [], [], [])
        print("no flows file; auth only", flush=True)
    else:
        f = stream_flows(flow_path, focus, red_times, min_t, MAX_TIME, FLOW_CAP, rng)
    ts = np.asarray(a[0] + f[0], dtype=np.int64)
    order = np.argsort(ts, kind="mergesort")
    t = ts[order]
    src_s = np.asarray(a[1] + f[1], dtype=object)[order]
    dst_s = np.asarray(a[2] + f[2], dtype=object)[order]
    feat = np.asarray(a[3] + f[3], dtype=np.float32)[order]
    y = np.asarray(a[4] + f[4], dtype=np.int8)[order]
    names = sorted(set(src_s.tolist()) | set(dst_s.tolist()))
    nid = {n: i for i, n in enumerate(names)}
    src = np.asarray([nid[x] for x in src_s], dtype=np.int32)
    dst = np.asarray([nid[x] for x in dst_s], dtype=np.int32)
    split = np.zeros(len(t), dtype=np.int8)
    for mask, cuts in ((y == 0, (0.70, 0.85)), (y == 1, (0.50, 0.70))):
        idx = np.where(mask)[0]
        if len(idx) == 0:
            continue
        aa, bb = int(len(idx) * cuts[0]), int(len(idx) * cuts[1])
        split[idx[aa:bb]] = 1
        split[idx[bb:]] = 2
    last = np.full(len(names), -1, dtype=np.int64)
    idle = np.zeros(len(t), dtype=np.float32)
    for i in range(len(t)):
        s = int(src[i])
        idle[i] = 0.0 if last[s] < 0 else float(t[i] - last[s])
        last[s] = int(t[i])
        last[int(dst[i])] = int(t[i])
    data = {
        "t": t,
        "src": src,
        "dst": dst,
        "feat": feat,
        "y": y,
        "split": split,
        "names": np.asarray(names, dtype=object),
        "idle": idle,
    }
    meta = {
        "n_events": int(len(t)),
        "n_nodes": int(len(names)),
        "n_malicious": int(y.sum()),
        "malicious_train": int(((split == 0) & (y == 1)).sum()),
        "malicious_val": int(((split == 1) & (y == 1)).sum()),
        "malicious_test": int(((split == 2) & (y == 1)).sum()),
        "n_train": int((split == 0).sum()),
        "n_val": int((split == 1).sum()),
        "n_test": int((split == 2).sum()),
        "auth_kept": len(a[0]),
        "flow_kept": len(f[0]),
        "t_min": int(t.min()),
        "t_max": int(t.max()),
    }
    print(json.dumps(meta, indent=2), flush=True)
    (RES).mkdir(parents=True, exist_ok=True)
    (RES / "slice_meta.json").write_text(json.dumps(meta, indent=2))
    np.savez_compressed(OUT / "lanl_slice.npz", **data)
    return data


def tensors(data, sl, device):
    return (
        torch.as_tensor(data["src"][sl], device=device, dtype=torch.long),
        torch.as_tensor(data["dst"][sl], device=device, dtype=torch.long),
        torch.as_tensor(data["t"][sl], device=device, dtype=torch.float32),
        torch.as_tensor(data["feat"][sl], device=device, dtype=torch.float32),
    )


def run_tgn(data, device):
    n_nodes = int(data["names"].shape[0])
    model = TGN(n_nodes, int(data["feat"].shape[1])).to(device)
    opt = Adam(model.parameters(), lr=1e-3)
    idx_tr = np.where(data["split"] == 0)[0]
    history = []
    for ep in range(1, EPOCHS + 1):
        model.train()
        model.reset_state()
        losses, mal_r, ben_r = [], [], []
        for i in range(0, len(idx_tr), BATCH):
            sl = idx_tr[i : i + BATCH]
            s, d, t, f = tensors(data, sl, device)
            y = torch.as_tensor(data["y"][sl], device=device, dtype=torch.float32)
            neg = torch.randint(0, n_nodes, d.shape, device=device)
            opt.zero_grad(set_to_none=True)
            loss, risk = model.train_step(s, d, t, f, y, neg)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            losses.append(float(loss.item()))
            r = risk.detach().cpu().numpy()
            yy = data["y"][sl]
            if (yy == 1).any():
                mal_r.append(r[yy == 1].mean())
            if (yy == 0).any():
                ben_r.append(r[yy == 0].mean())
        row = {
            "epoch": ep,
            "loss": float(np.mean(losses)),
            "mal_risk": float(np.mean(mal_r) if mal_r else 0),
            "ben_risk": float(np.mean(ben_r) if ben_r else 0),
        }
        history.append(row)
        print(row, flush=True)
    CKPT.mkdir(parents=True, exist_ok=True)
    torch.save({"state": model.state_dict(), "n_nodes": n_nodes, "feat_dim": int(data["feat"].shape[1])}, CKPT / "tgn.pt")
    (RES / "tgn_history.json").write_text(json.dumps(history, indent=2))
    return model


@torch.no_grad()
def score_tgn(model, data, device):
    model.eval()
    model.reset_state()
    risk = np.zeros(len(data["t"]), dtype=np.float32)
    for i in range(0, len(data["t"]), BATCH):
        sl = slice(i, i + BATCH)
        s, d, t, f = tensors(data, sl, device)
        out = model.score(s, d, t, f)
        model.observe(s, d, t, f)
        risk[sl] = out["risk"].cpu().numpy()
    return risk


def baseline_X(data):
    return np.concatenate([np.log1p(data["idle"]).reshape(-1, 1), data["feat"]], axis=1)


def train_baselines(data):
    X, y, split = baseline_X(data), data["y"].astype(np.int32), data["split"]
    tr = split == 0
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    spw = max((y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1), 1.0)
    xgb = XGBClassifier(
        n_estimators=250,
        max_depth=6,
        learning_rate=0.08,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=spw,
        eval_metric="logloss",
        n_jobs=4,
        tree_method="hist",
    )
    xgb.fit(Xs[tr], y[tr])
    iso = IsolationForest(n_estimators=200, contamination=0.02, random_state=0, n_jobs=4)
    iso.fit(Xs[tr][y[tr] == 0] if (y[tr] == 0).any() else Xs[tr])
    n_nodes = int(data["names"].shape[0])
    sage = GraphSAGE(n_nodes, int(data["feat"].shape[1]))
    a = torch.zeros(n_nodes, n_nodes)
    for s, d in zip(data["src"][tr].tolist(), data["dst"][tr].tolist()):
        a[s, d] += 1
        a[d, s] += 1
    a = a + torch.eye(n_nodes)
    adj = a / a.sum(dim=1, keepdim=True).clamp(min=1)
    opt = Adam(sage.parameters(), lr=1e-3)
    src = torch.as_tensor(data["src"][tr], dtype=torch.long)
    dst = torch.as_tensor(data["dst"][tr], dtype=torch.long)
    feat = torch.as_tensor(data["feat"][tr], dtype=torch.float32)
    yy = torch.as_tensor(y[tr], dtype=torch.float32)
    w = torch.where(yy > 0, torch.full_like(yy, 12.0), torch.ones_like(yy))
    sage.train()
    for ep in range(8):
        opt.zero_grad(set_to_none=True)
        h = sage.node_repr(adj)
        loss = F.binary_cross_entropy_with_logits(sage.score(h, src, dst, feat), yy, weight=w)
        loss.backward()
        opt.step()
        print(f"sage {ep+1} loss={loss.item():.4f}", flush=True)
    torch.save({"state": sage.state_dict(), "n_nodes": n_nodes, "feat_dim": int(data["feat"].shape[1])}, CKPT / "sage.pt")
    xgb_s = xgb.predict_proba(Xs)[:, 1]
    iso_s = -iso.score_samples(Xs)
    iso_s = (iso_s - iso_s.min()) / (iso_s.max() - iso_s.min() + 1e-8)
    sage.eval()
    with torch.no_grad():
        h = sage.node_repr(adj)
        sage_s = torch.sigmoid(
            sage.score(
                h,
                torch.as_tensor(data["src"], dtype=torch.long),
                torch.as_tensor(data["dst"], dtype=torch.long),
                torch.as_tensor(data["feat"], dtype=torch.float32),
            )
        ).numpy()
    return {"XGBoost": xgb_s, "IsolationForest": iso_s, "GraphSAGE": sage_s}


def choose_thr(y, s, max_fpr=0.05):
    qs = np.unique(np.quantile(s, np.linspace(0.5, 0.999, 80)))
    best_t, best_f1 = float(np.median(s)), -1.0
    for t in qs:
        pred = s >= t
        tp = int(((y == 1) & pred).sum())
        fp = int(((y == 0) & pred).sum())
        fn = int(((y == 1) & ~pred).sum())
        prec = tp / max(tp + fp, 1)
        rec = tp / max(tp + fn, 1)
        f1 = 2 * prec * rec / max(prec + rec, 1e-12)
        fpr = fp / max(int((y == 0).sum()), 1)
        if fpr <= max_fpr and f1 > best_f1:
            best_f1, best_t = f1, float(t)
    return best_t


def metrics_row(name, scores, data):
    y, split = data["y"], data["split"]
    thr = choose_thr(y[split == 1], scores[split == 1])
    pred = (scores >= thr).astype(np.int8)
    yt, pt, st = y[split == 2], pred[split == 2], scores[split == 2]
    tp = int(((yt == 1) & (pt == 1)).sum())
    fp = int(((yt == 0) & (pt == 1)).sum())
    tn = int(((yt == 0) & (pt == 0)).sum())
    fn = int(((yt == 1) & (pt == 0)).sum())
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    f1 = 2 * prec * rec / max(prec + rec, 1e-12)
    fpr = fp / max(fp + tn, 1)
    mal = np.where(yt == 1)[0]
    delay = float("nan")
    if len(mal):
        hits = np.where((pt == 1) & (np.arange(len(yt)) >= mal[0]))[0]
        if len(hits):
            delay = float(data["t"][split == 2][hits[0]] - data["t"][split == 2][mal[0]])
    return {
        "model": name,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "fpr": fpr,
        "roc_auc": float(roc_auc_score(yt, st)) if yt.min() != yt.max() else float("nan"),
        "pr_auc": float(average_precision_score(yt, st)) if yt.min() != yt.max() else float("nan"),
        "detection_delay": delay,
        "threshold": thr,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def main():
    global RAW
    RAW = find_raw()
    CKPT.mkdir(parents=True, exist_ok=True)
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "figures").mkdir(exist_ok=True)
    data = build_slice(RAW)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device", device, flush=True)
    model = run_tgn(data, device)
    scores = {"TGN": score_tgn(model, data, device)}
    scores.update(train_baselines(data))
    rows = [metrics_row(k, v, data) for k, v in scores.items()]
    keys = list(rows[0].keys())
    with (RES / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    te = data["split"] == 2
    yt = data["y"][te]
    plt.figure(figsize=(6, 4.5))
    for name, s in scores.items():
        order = np.argsort(-s[te])
        y = yt[order]
        tp, fp = np.cumsum(y == 1), np.cumsum(y == 0)
        plt.plot(fp / max((yt == 0).sum(), 1), tp / max((yt == 1).sum(), 1), label=name, linewidth=1.4)
    plt.plot([0, 1], [0, 1], color="#888", linestyle="--", linewidth=0.8)
    plt.xlabel("False positive rate")
    plt.ylabel("Recall")
    plt.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(RES / "figures" / "roc.png", dpi=200)
    plt.close()
    plt.figure(figsize=(6, 4.5))
    prevalence = float((yt == 1).mean())
    for name, s in scores.items():
        order = np.argsort(-s[te])
        y = yt[order]
        tp = np.cumsum(y == 1)
        fp = np.cumsum(y == 0)
        rec = tp / max(int((yt == 1).sum()), 1)
        prec = tp / np.maximum(tp + fp, 1)
        plt.plot(rec, prec, label=name, linewidth=1.4)
    plt.axhline(prevalence, color="#888", linestyle="--", linewidth=0.8, label=f"random ({prevalence:.4f})")
    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.ylim(0, min(1.0, max(0.05, prevalence * 80)))
    plt.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(RES / "figures" / "pr.png", dpi=200)
    plt.close()
    lines = [
        "# Kaggle LANL numbers",
        "",
        "Fair slice: red-team hosts, reservoir-sampled benign across time. Features for XGB/IF: log1p(host idle) + edge fields (no global file dt).",
        "",
        "| Model | F1 | PR-AUC | ROC-AUC | FPR | Recall | Delay |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['model']} | {r['f1']:.3f} | {r['pr_auc']:.3f} | {r['roc_auc']:.3f} | {r['fpr']:.4f} | {r['recall']:.3f} | {r['detection_delay']} |"
        )
    (RES / "paper_numbers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines), flush=True)
    print("wrote", RES, CKPT, flush=True)
    # Flatten copies so the Kaggle Output pane lists them
    import shutil

    for src in CKPT.glob("*.pt"):
        shutil.copy2(src, OUT / src.name)
        print("copied", OUT / src.name, flush=True)


if __name__ == "__main__":
    main()
