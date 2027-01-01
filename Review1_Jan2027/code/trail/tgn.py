"""TRAIL encoder: a temporal graph network with host memory, credential memory and three surprise heads.

Trained with no attack labels. It learns to tell real events from corrupted ones:
  view "source"      does this credential normally appear on this source host?
  view "destination" does this source (with this credential) normally reach this destination?
  view "manner"      is this the usual login type / service / size for this pair?
Surprise is the negative logit (views 1-2) or the negative log-probability (view 3).
"""
import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from .stream import PairTable, FlowTable

PF, NF = 5, 4


class TimeEnc(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.register_buffer("w", 1.0 / 10 ** torch.linspace(0, 7, d // 2))

    def forward(self, dt):
        x = dt[..., None] * self.w
        return torch.cat([torch.cos(x), torch.sin(x)], -1)


def mlp(i, h, o):
    return nn.Sequential(nn.Linear(i, h), nn.LayerNorm(h), nn.GELU(), nn.Linear(h, o))


class Trail(nn.Module):
    def __init__(self, n_host, n_cred, cat_sizes, dim=64, k=10, use_memory=True, use_neighbors=True,
                 use_pairs=True, use_cred=True, use_flows=False, seed=0):
        super().__init__()
        self.H, self.U, self.cat_sizes, self.D, self.K = n_host, max(n_cred, 1), tuple(cat_sizes), dim, k
        self.use_memory, self.use_neighbors, self.use_pairs = use_memory, use_neighbors, use_pairs
        self.use_cred, self.use_flows = use_cred and n_cred > 0, use_flows
        g = torch.Generator().manual_seed(seed + 77)
        sig = lambda n: F.normalize(torch.randn(n, 32, generator=g), dim=-1)
        self.register_buffer("sig_h", sig(self.H), persistent=False)   # fixed random codes, not learned ids
        self.register_buffer("sig_u", sig(self.U), persistent=False)
        S = 32
        self.te = TimeEnc(16)
        self.cat_emb = nn.ModuleList([nn.Embedding(c, 16) for c in self.cat_sizes])
        C = 16
        raw = S * 2 + S + 16 + C + 2
        self.msg_h, self.msg_u = nn.Linear(raw, dim), nn.Linear(raw, dim)
        self.gru_h, self.gru_u = nn.GRUCell(dim, dim), nn.GRUCell(dim, dim)
        self.kv_s, self.kv_u = nn.Linear(S + S + 16 + C, 2 * dim), nn.Linear(S + S + 16 + C, 2 * dim)
        self.q_s, self.q_u = nn.Linear(dim + NF, dim), nn.Linear(dim + NF, dim)
        self.emb_s, self.emb_u = mlp(2 * dim + NF, dim, dim), mlp(2 * dim + NF, dim, dim)
        self.cand = nn.Linear(dim + S + NF, dim)
        self.qd, self.qa = mlp(2 * dim, dim, dim), mlp(dim, dim, dim)
        self.rd, self.ra = nn.Linear(dim, 16), nn.Linear(dim, 16)
        fl = FlowTable.N if use_flows else 0
        self.pd, self.pa = mlp(2 * PF + NF + 16 + fl, 64, 1), mlp(PF + NF + 16, 64, 1)
        self.ctx = nn.ModuleList([mlp(3 * dim + 3 * PF + fl + C, dim, c) for c in self.cat_sizes])
        self.cnt_mix = nn.ModuleList([mlp(6, 16, 1) for _ in self.cat_sizes])

    # ---------- state ----------
    def attach(self, stream, device):
        """Allocate exact causal state for this stream's entities."""
        st, self.dev = stream, device
        c = st.cred.clip(min=0)
        self.sd, self.us, self.ud = PairTable(st.src, st.dst, self.H, device), PairTable(c, st.src, self.H, device), PairTable(c, st.dst, self.H, device)
        self.fl = FlowTable(st.flows, self.H, device) if self.use_flows else None
        self._columns(st, c)
        self.reset_state()
        return self

    def _columns(self, st, c):
        """Event columns. Source and destination stay on the device as int32 (negatives are drawn from them); the rest is moved batch by batch."""
        i32 = lambda a: torch.from_numpy(np.ascontiguousarray(a).astype(np.int32, copy=False))
        self._src, self._dst = i32(st.src).to(self.dev), i32(st.dst).to(self.dev)
        self._t, self._u, self._x = torch.from_numpy(np.ascontiguousarray(st.t).astype(np.float32)), i32(c), i32(st.cats)

    def rows(self, i, j):
        k = slice(i, j)
        return (self._t[k].to(self.dev), self._src[k].long(), self._dst[k].long(), self._u[k].to(self.dev).long(), self._x[k].to(self.dev).long())

    def reset_state(self):
        d, z = self.dev, torch.zeros
        for tab in (self.sd, self.us, self.ud, self.fl):
            if tab is not None:
                tab.reset()
        self.mem_h, self.mem_u = z(self.H, self.D, device=d), z(self.U, self.D, device=d)
        self.out_h, self.in_h, self.n_u = z(self.H, device=d), z(self.H, device=d), z(self.U, device=d)
        self.last_h, self.last_u = z(self.H, device=d), z(self.U, device=d)
        self.tab = [[z(self.H, c, device=d), z(self.H, c, device=d), z(self.U, c, device=d)] for c in self.cat_sizes]
        K = self.K
        mk = lambda n: dict(a=z(n, K, dtype=torch.long, device=d), b=z(n, K, dtype=torch.long, device=d), t=z(n, K, device=d),
                            c=z(n, K, dtype=torch.long, device=d), m=z(n, K, dtype=torch.bool, device=d), p=z(n, dtype=torch.long, device=d))
        self.nb_s, self.nb_u = mk(self.H), mk(self.U)
        self.slot_h, self.slot_u = torch.full((self.H,), -1, device=d), torch.full((self.U,), -1, device=d)
        self.pend = None

    def snapshot(self):
        """A true copy of everything the model remembers so far (not the weights). Without clone(), a CPU snapshot would keep changing."""
        cpu = lambda v: v.detach().cpu().clone() if torch.is_tensor(v) else [cpu(x) for x in v] if isinstance(v, (list, tuple)) else {k: cpu(x) for k, x in v.items()} if isinstance(v, dict) else v
        out = {k: cpu(getattr(self, k)) for k in ("mem_h", "mem_u", "out_h", "in_h", "n_u", "last_h", "last_u", "tab", "nb_s", "nb_u", "pend")}
        for k in ("sd", "us", "ud"):
            t = getattr(self, k); on = t.cnt > 0
            out[k] = cpu([t.keys[on], t.last[on], t.cnt[on]])
        return out

    def restore(self, snap):
        """Load a snapshot after attach(). Pairs needed by the attached stream are kept alongside the remembered ones."""
        dev = lambda v: v.to(self.dev).clone() if torch.is_tensor(v) else [dev(x) for x in v] if isinstance(v, (list, tuple)) else {k: dev(x) for k, x in v.items()} if isinstance(v, dict) else v
        self.reset_state()
        for k in ("mem_h", "mem_u", "out_h", "in_h", "n_u", "last_h", "last_u", "tab", "nb_s", "nb_u", "pend"):
            setattr(self, k, dev(snap[k]))
        for k in ("sd", "us", "ud"):
            t = getattr(self, k); keys, last, cnt = dev(snap[k])
            t.add_keys(keys); i = torch.searchsorted(t.keys, keys)
            t.last[i], t.cnt[i] = last, cnt
        return self

    def replace_tail(self, stream, done):
        """Swap in a stream whose first `done` events are the ones already observed (used when events are added live)."""
        c = stream.cred.clip(min=0)
        self._columns(stream, c)
        S, D, U = self._src[done:].long(), self._dst[done:].long(), self._u[done:].to(self.dev).long()
        for tab, x, y in ((self.sd, S, D), (self.us, U, S), (self.ud, U, D)):
            tab.add_keys(torch.unique(x * self.H + y))

    def _flush(self):
        """Apply the previous batch's messages with the GRU (gradient flows through this step)."""
        if self.pend is None or not self.use_memory:
            self.new_h = self.new_u = None
            return
        (ih, rh), (iu, ru) = self.pend
        self.new_h = self.gru_h(self.msg_h(rh), self.mem_h[ih])
        self.new_u = self.gru_u(self.msg_u(ru), self.mem_u[iu])
        self.ids_h, self.ids_u = ih, iu
        self.slot_h[ih] = torch.arange(len(ih), device=self.dev)
        self.slot_u[iu] = torch.arange(len(iu), device=self.dev)

    def _commit(self):
        if self.new_h is not None:
            self.mem_h[self.ids_h] = self.new_h.detach()
            self.mem_u[self.ids_u] = self.new_u.detach()
            self.slot_h[self.ids_h] = -1
            self.slot_u[self.ids_u] = -1

    def _mem(self, which, ids):
        mem, slot, new = (self.mem_h, self.slot_h, self.new_h) if which == "h" else (self.mem_u, self.slot_u, self.new_u)
        m = mem[ids]
        if new is None:
            return m
        p = slot[ids]
        return torch.where((p >= 0)[..., None], new[p.clamp(min=0)], m)

    def _nf_h(self, ids, now):
        o, i = self.out_h[ids], self.in_h[ids]
        seen = ((o + i) > 0).float()
        return torch.stack([torch.log1p(o) / 8, torch.log1p(i) / 8, torch.log1p((now - self.last_h[ids]).clamp(min=0)) / 10 * seen, seen], -1)

    def _nf_u(self, ids, now):
        n = self.n_u[ids]
        seen = (n > 0).float()
        return torch.stack([torch.log1p(n) / 8, torch.zeros_like(n), torch.log1p((now - self.last_u[ids]).clamp(min=0)) / 10 * seen, seen], -1)

    def _attend(self, q, nb, ids, now, kv, sig_a, sig_b):
        if not self.use_neighbors:
            return torch.zeros_like(q)
        m = nb["m"][ids]
        x = torch.cat([sig_a[nb["a"][ids]], sig_b[nb["b"][ids]], self.te((now[:, None] - nb["t"][ids]).clamp(min=0)), self.cat_emb[0](nb["c"][ids])], -1)
        k, v = kv(x).chunk(2, -1)
        w = (k * q[:, None]).sum(-1) / math.sqrt(self.D)
        w = torch.softmax(w.masked_fill(~m, -1e4), -1) * m
        return (w[..., None] * v).sum(1)

    # ---------- scoring ----------
    def forward(self, i, j, neg_d=None, neg_s=None):
        now, s, d, u, x = self.rows(i, j)
        if self.fl is not None:
            self.fl.advance(float(now[0]))
        self._flush()
        fs, fu = self._nf_h(s, now), self._nf_u(u, now)
        ms, mu = self._mem("h", s), self._mem("u", u)
        if not self.use_cred:
            fu, mu = torch.zeros_like(fu), torch.zeros_like(mu)
        zs = self.emb_s(torch.cat([ms, self._attend(self.q_s(torch.cat([ms, fs], -1)), self.nb_s, s, now, self.kv_s, self.sig_h, self.sig_u), fs], -1))
        zu = self.emb_u(torch.cat([mu, self._attend(self.q_u(torch.cat([mu, fu], -1)), self.nb_u, u, now, self.kv_u, self.sig_h, self.sig_h), fu], -1))
        if not self.use_cred:
            zu = torch.zeros_like(zu)
        qd, qa = self.qd(torch.cat([zs, zu], -1)), self.qa(zu)
        rd, ra = self.rd(qd), self.ra(qa)
        pz = 1.0 if self.use_pairs else 0.0
        cz = pz if self.use_cred else 0.0

        def dst_logit(c):
            n = now[:, None].expand_as(c)
            S, U = s[:, None].expand_as(c), u[:, None].expand_as(c)
            f = self._nf_h(c, n)
            k = self.cand(torch.cat([self._mem("h", c), self.sig_h[c], f], -1))
            parts = [self.sd.features(S, c, n) * pz, self.ud.features(U, c, n) * cz, f, rd[:, None].expand(-1, c.shape[1], -1)]
            if self.fl is not None:
                parts.append(self.fl.features(S, c, n))
            return (qd[:, None] * k).sum(-1) / math.sqrt(self.D) + self.pd(torch.cat(parts, -1))[..., 0], k

        def src_logit(c):
            n = now[:, None].expand_as(c)
            f = self._nf_h(c, n)
            k = self.cand(torch.cat([self._mem("h", c), self.sig_h[c], f], -1))
            return (qa[:, None] * k).sum(-1) / math.sqrt(self.D) + self.pa(torch.cat([self.us.features(u[:, None].expand_as(c), c, n) * pz, f, ra[:, None].expand(-1, c.shape[1], -1)], -1))[..., 0]

        cd = d[:, None] if neg_d is None else torch.cat([d[:, None], neg_d], 1)
        ld, kd = dst_logit(cd)
        la = None
        if self.use_cred:
            la = src_logit(s[:, None] if neg_s is None else torch.cat([s[:, None], neg_s], 1))
        pf = [self.sd.features(s, d, now) * pz, self.us.features(u, s, now) * cz, self.ud.features(u, d, now) * cz]
        if self.fl is not None:
            pf.append(self.fl.features(s, d, now))
        prev, lc = torch.zeros(j - i, 16, device=self.dev), []
        for c, size in enumerate(self.cat_sizes):
            h = self.ctx[c](torch.cat([zs, zu, kd[:, 0], *pf, prev], -1))
            ts, td, tu = self.tab[c][0][s], self.tab[c][1][d], self.tab[c][2][u] * (1.0 if self.use_cred else 0.0)
            cnt = torch.stack([torch.log1p(ts) / 5, torch.log1p(td) / 5, torch.log1p(tu) / 5,
                               ts / (ts.sum(-1, keepdim=True) + 1), td / (td.sum(-1, keepdim=True) + 1), tu / (tu.sum(-1, keepdim=True) + 1)], -1)
            lc.append(F.cross_entropy(h + self.cnt_mix[c](cnt)[..., 0], x[:, c], reduction="none"))
            prev = prev + self.cat_emb[c](x[:, c])
        return la, ld, lc

    def surprise(self, la, ld, lc):
        cols = [(-la[:, 0]) if la is not None else torch.zeros_like(ld[:, 0]), -ld[:, 0]] + lc
        return torch.stack(cols, 1)

    # ---------- state update ----------
    @torch.no_grad()
    def observe(self, i, j):
        self._commit()
        now, s, d, u, x = self.rows(i, j)
        n = j - i
        if self.use_memory:
            ce = sum(self.cat_emb[c](x[:, c]) for c in range(len(self.cat_sizes)))
            role = torch.zeros(n, 2, device=self.dev)
            ids = torch.cat([s, d])
            other = torch.cat([d, s])
            tt = torch.cat([now, now])
            r = torch.cat([role + torch.tensor([1.0, 0], device=self.dev), role + torch.tensor([0, 1.0], device=self.dev)])
            last = torch.full((self.H,), -1, device=self.dev)
            order = torch.arange(n, device=self.dev).repeat(2) * 2 + torch.arange(2, device=self.dev).repeat_interleave(n)
            last.scatter_reduce_(0, ids, order, "amax", include_self=False)
            sel = last[ids] == order
            uu = torch.cat([u, u])
            rh = torch.cat([self.sig_h[other], self.sig_u[uu] * (1.0 if self.use_cred else 0.0), self.sig_h[ids], self.te(tt - self.last_h[ids]), torch.cat([ce, ce]), r], -1)[sel]
            lu = torch.full((self.U,), -1, device=self.dev)
            o2 = torch.arange(n, device=self.dev)
            lu.scatter_reduce_(0, u, o2, "amax", include_self=False)
            su = lu[u] == o2
            ru = torch.cat([self.sig_h[s], self.sig_h[d], self.sig_u[u], self.te(now - self.last_u[u]), ce, role], -1)[su]
            self.pend = ((ids[sel], rh), (u[su], ru))
        if self.use_neighbors:
            self._push(self.nb_s, s, d, u, now, x[:, 0])
            self._push(self.nb_u, u, s, d, now, x[:, 0])
        for tab, a, b in ((self.sd, s, d), (self.us, u, s), (self.ud, u, d)):
            tab.update(a, b, now)
        one = torch.ones(n, device=self.dev)
        self.out_h.index_add_(0, s, one); self.in_h.index_add_(0, d, one); self.n_u.index_add_(0, u, one)
        self.last_h.scatter_reduce_(0, s, now, "amax"); self.last_h.scatter_reduce_(0, d, now, "amax"); self.last_u.scatter_reduce_(0, u, now, "amax")
        for c in range(len(self.cat_sizes)):
            for tab, ids, nc in zip(self.tab[c], (s, d, u), (self.H, self.H, self.U)):
                tab.view(-1).index_add_(0, ids * self.cat_sizes[c] + x[:, c], one)

    def _push(self, nb, ids, a, b, now, c):
        K, n = self.K, len(ids)
        order = torch.sort(ids, stable=True).indices
        g = ids[order]
        start = torch.ones(n, dtype=torch.bool, device=self.dev)
        start[1:] = g[1:] != g[:-1]
        pos = torch.arange(n, device=self.dev)
        first = torch.cummax(torch.where(start, pos, 0), 0).values
        rank = pos - first
        size = torch.zeros(nb["p"].shape[0], dtype=torch.long, device=self.dev).index_add_(0, ids, torch.ones_like(ids))
        keep = size[g] - rank <= K
        o, g, rank = order[keep], g[keep], rank[keep]
        slot = (nb["p"][g] + rank) % K
        nb["a"][g, slot], nb["b"][g, slot], nb["t"][g, slot], nb["c"][g, slot], nb["m"][g, slot] = a[o], b[o], now[o], c[o], True
        nb["p"] += size
