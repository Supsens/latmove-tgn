"""Comparison methods. They read the same causal counters as TRAIL, so none sees the future."""
import numpy as np
import torch
import torch.nn.functional as F
from .stream import PairTable
from .tgn import Trail


@torch.no_grad()
def causal_features(stream, device, batch=2048):
    """Counters and recencies for (s,d), (u,s), (u,d), hosts and users, read before each batch is added."""
    m = Trail(stream.n_host, stream.n_cred, stream.cat_sizes, dim=4, k=1, use_memory=False, use_neighbors=False).to(device).attach(stream, device)
    m.new_h = m.new_u = None
    out = np.empty((len(stream), 15 + 8 + 2 * len(stream.cat_sizes) + 2), np.float32)
    has_u = stream.n_cred > 0
    day = torch.from_numpy((stream.t % 86400) / 86400 * 2 * np.pi).to(device, torch.float32)
    for i, j in stream.batches(0, len(stream), batch):
        now, s, d, u, x = m.rows(i, j)
        f = [m.sd.features(s, d, now), m.us.features(u, s, now) * has_u, m.ud.features(u, d, now) * has_u, m._nf_h(s, now), m._nf_h(d, now)]
        for c in range(x.shape[1]):
            ts, td = m.tab[c][0][s], m.tab[c][1][d]
            f += [(ts.gather(1, x[:, c:c + 1]) + 1) / (ts.sum(1, keepdim=True) + 1), (td.gather(1, x[:, c:c + 1]) + 1) / (td.sum(1, keepdim=True) + 1)]
        f += [torch.cos(day[i:j])[:, None], torch.sin(day[i:j])[:, None]]
        out[i:j] = torch.cat(f, 1).cpu().numpy()
        m.observe(i, j)
    return out


def rarity(feat):
    """EdgeBank-style memorisation: how rarely were (s,d), (u,s) and (u,d) seen before? No learning."""
    return -(feat[:, 1] + feat[:, 6] + feat[:, 11])


def first_seen(feat):
    """Plain EdgeBank: 1 if the host pair is new, else 0."""
    return 1.0 - feat[:, 0]


def isolation_forest(feat, lo, hi, seed=0):
    from sklearn.ensemble import IsolationForest
    g = np.random.default_rng(seed)
    idx = g.choice(np.arange(lo, hi), min(200000, hi - lo), replace=False)
    m = IsolationForest(n_estimators=200, max_samples=4096, random_state=seed, n_jobs=-1).fit(feat[idx])
    return np.concatenate([-m.score_samples(feat[a:a + 1_000_000]) for a in range(0, len(feat), 1_000_000)])


def xgboost_supervised(feat, cats, y, train_idx, seed=0, device="cpu"):
    """Supervised reference: the only method that is shown attack labels while fitting."""
    import xgboost as xgb
    X = np.concatenate([feat, cats.astype(np.float32)], 1)
    yt = (y[train_idx] > 0).astype(int)
    m = xgb.XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.1, subsample=0.8, colsample_bytree=0.8, tree_method="hist",
                          scale_pos_weight=float(np.sqrt((yt == 0).sum() / max(yt.sum(), 1))), random_state=seed, n_jobs=-1, device=device)
    m.fit(X[train_idx], yt)
    return np.concatenate([m.predict_proba(X[a:a + 2_000_000])[:, 1] for a in range(0, len(X), 2_000_000)])


class StaticSage(torch.nn.Module):
    """Two-layer GraphSAGE autoencoder on one fixed graph built from the fitting period (no time)."""

    def __init__(self, d_in, d=64):
        super().__init__()
        self.a, self.b = torch.nn.Linear(2 * d_in, d), torch.nn.Linear(2 * d, d)
        self.hs, self.hd = torch.nn.Linear(d, d), torch.nn.Linear(d, d)
        self.bias = torch.nn.Parameter(torch.zeros(1))

    def forward(self, x, adj, deg):
        for lin in (self.a, self.b):
            x = F.normalize(F.gelu(lin(torch.cat([x, torch.sparse.mm(adj, x) / deg], 1))), dim=1)
        return self.hs(x), self.hd(x)


def static_graph(stream, train_end, device, epochs=200, seed=0):
    torch.manual_seed(seed)
    H = stream.n_host
    key = np.unique(stream.src[:train_end].astype(np.int64) * H + stream.dst[:train_end])
    s, d = torch.from_numpy(key // H).to(device), torch.from_numpy(key % H).to(device)
    idx = torch.cat([torch.stack([s, d]), torch.stack([d, s])], 1)
    adj = torch.sparse_coo_tensor(idx, torch.ones(idx.shape[1], device=device), (H, H)).coalesce()
    deg = torch.sparse.sum(adj, 1).to_dense().clamp(min=1)[:, None]
    g = torch.Generator().manual_seed(seed)
    out_deg, in_deg = torch.bincount(s, minlength=H).float(), torch.bincount(d, minlength=H).float()
    x = torch.cat([F.normalize(torch.randn(H, 64, generator=g), dim=1).to(device), torch.log1p(out_deg)[:, None] / 5, torch.log1p(in_deg)[:, None] / 5], 1)
    m = StaticSage(66).to(device)
    opt = torch.optim.Adam(m.parameters(), 5e-3)
    for _ in range(epochs):
        p = torch.randint(0, len(s), (min(len(s), 200000),), device=device)
        hs, hd = m(x, adj, deg)
        pos = (hs[s[p]] * hd[d[p]]).sum(1) + m.bias
        nd = torch.where(torch.rand(len(p), device=device) < .5, torch.randint(0, H, (len(p),), device=device), d[torch.randint(0, len(d), (len(p),), device=device)])
        loss = F.softplus(-pos).mean() + F.softplus((hs[s[p]] * hd[nd]).sum(1) + m.bias).mean()
        opt.zero_grad(); loss.backward(); opt.step()
    with torch.no_grad():
        hs, hd = m(x, adj, deg)
        S, D = torch.from_numpy(stream.src.astype(np.int64)), torch.from_numpy(stream.dst.astype(np.int64))
        return np.concatenate([-((hs[S[a:a + 1_000_000].to(device)] * hd[D[a:a + 1_000_000].to(device)]).sum(1)).cpu().numpy() for a in range(0, len(S), 1_000_000)])
