"""XGBoost, Isolation Forest, and a static GraphSAGE on the same events."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
except ImportError:  # pragma: no cover
    torch = None  # type: ignore
    nn = None  # type: ignore
    F = None  # type: ignore


def edge_table(src: np.ndarray, dst: np.ndarray, t: np.ndarray, feat: np.ndarray) -> np.ndarray:
    dt = np.diff(t, prepend=t[0]).astype(np.float32)
    return np.concatenate([dt.reshape(-1, 1), feat], axis=1)


@dataclass
class XGBModel:
    model: XGBClassifier
    scaler: StandardScaler

    def predict_risk(self, X: np.ndarray) -> np.ndarray:
        Xs = self.scaler.transform(X)
        return self.model.predict_proba(Xs)[:, 1]


def train_xgb(X: np.ndarray, y: np.ndarray) -> XGBModel:
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    spw = max((y == 0).sum() / max((y == 1).sum(), 1), 1.0)
    model = XGBClassifier(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.08,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=spw,
        eval_metric="logloss",
        n_jobs=4,
        tree_method="hist",
    )
    model.fit(Xs, y)
    return XGBModel(model=model, scaler=scaler)


@dataclass
class IFModel:
    model: IsolationForest
    scaler: StandardScaler

    def predict_risk(self, X: np.ndarray) -> np.ndarray:
        Xs = self.scaler.transform(X)
        s = -self.model.score_samples(Xs)
        s = (s - s.min()) / (s.max() - s.min() + 1e-8)
        return s.astype(np.float32)


def train_iforest(X: np.ndarray) -> IFModel:
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    model = IsolationForest(n_estimators=200, contamination=0.02, random_state=0, n_jobs=4)
    model.fit(Xs)
    return IFModel(model=model, scaler=scaler)


class GraphSAGE(nn.Module):
    def __init__(self, n_nodes: int, feat_dim: int, hid: int = 64) -> None:
        super().__init__()
        self.emb = nn.Embedding(n_nodes, hid)
        self.w1 = nn.Linear(hid * 2, hid)
        self.w2 = nn.Linear(hid * 2, hid)
        self.head = nn.Sequential(nn.Linear(hid * 2 + feat_dim, 64), nn.ReLU(), nn.Linear(64, 1))

    def node_repr(self, adj_mean: torch.Tensor) -> torch.Tensor:
        h0 = self.emb.weight
        h1 = F.relu(self.w1(torch.cat([h0, adj_mean @ h0], dim=-1)))
        h2 = F.relu(self.w2(torch.cat([h1, adj_mean @ h1], dim=-1)))
        return h2

    def score(self, h: torch.Tensor, src: torch.Tensor, dst: torch.Tensor, feat: torch.Tensor) -> torch.Tensor:
        return self.head(torch.cat([h[src], h[dst], feat], dim=-1)).squeeze(-1)


def build_norm_adj(n_nodes: int, src: np.ndarray, dst: np.ndarray) -> "torch.Tensor":
    a = torch.zeros(n_nodes, n_nodes)
    for s, d in zip(src.tolist(), dst.tolist()):
        a[s, d] += 1
        a[d, s] += 1
    a = a + torch.eye(n_nodes)
    deg = a.sum(dim=1, keepdim=True).clamp(min=1)
    return a / deg
