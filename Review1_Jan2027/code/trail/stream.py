"""Time-ordered event stream and the exact causal state used by the model."""
from dataclasses import dataclass, field
import numpy as np
import torch


@dataclass
class Stream:
    """One row per event, sorted by time. cred may be all -1 when a dataset has no user names."""
    t: np.ndarray
    src: np.ndarray
    dst: np.ndarray
    cred: np.ndarray
    cats: np.ndarray                      # [n, C] categorical descriptors (type of login, service, size bin)
    n_host: int
    n_cred: int
    cat_sizes: tuple
    y: np.ndarray = None                  # labels: used ONLY by the evaluation code
    flows: dict = None                    # optional hourly flow totals: hour, src, dst, flows, bytes, tcp
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        assert np.all(np.diff(self.t) >= 0), "stream must be time ordered"
        self.cats = np.asarray(self.cats, np.int64).reshape(len(self.t), -1)

    def __len__(self):
        return len(self.t)

    def batches(self, lo, hi, size):
        """Index ranges that never split events sharing a timestamp."""
        i = lo
        while i < hi:
            j = min(i + size, hi)
            if j < hi:
                j = int(np.searchsorted(self.t, self.t[j - 1], side="right"))
                j = min(j, hi)
            yield i, j
            i = j


class PairTable:
    """Exact last-seen time and count for pairs (a, b). Unseen pairs read as zero."""

    def __init__(self, a, b, nb, device):
        self.nb = nb
        key = a.astype(np.int64) * nb
        key += b
        self.keys = torch.from_numpy(np.unique(key)).to(device)
        self.reset()

    def reset(self):
        self.last = torch.zeros(len(self.keys), device=self.keys.device)
        self.cnt = torch.zeros(len(self.keys), device=self.keys.device)

    def add_keys(self, keys):
        """Make room for more pairs without losing what is already stored."""
        new = torch.unique(torch.cat([self.keys, keys]))
        i = torch.searchsorted(new, self.keys)
        last, cnt = torch.zeros(len(new), device=new.device), torch.zeros(len(new), device=new.device)
        last[i], cnt[i] = self.last, self.cnt
        self.keys, self.last, self.cnt = new, last, cnt

    def index(self, a, b):
        k = a * self.nb + b
        i = torch.searchsorted(self.keys, k).clamp_(max=len(self.keys) - 1)
        return i, self.keys[i] == k

    def features(self, a, b, now):
        i, ok = self.index(a, b)
        c = torch.where(ok, self.cnt[i], 0.0)
        seen = (c > 0).float()
        dt = (now - self.last[i]).clamp(min=0) * seen
        return torch.stack([seen, torch.log1p(c) / 5, torch.log1p(dt) / 10 * seen,
                            torch.exp(-dt / 3600) * seen, torch.exp(-dt / 86400) * seen], -1)

    def update(self, a, b, now):
        i, ok = self.index(a, b)
        i, now = i[ok], now[ok]
        self.cnt.index_add_(0, i, torch.ones_like(now))
        self.last.scatter_reduce_(0, i, now, "amax")


class FlowTable:
    """Network-flow context: totals become visible only after their hour has finished."""
    N = 4

    def __init__(self, flows, nb, device):
        self.nb = nb
        key = flows["src"].astype(np.int64) * nb + flows["dst"]
        self.ukeys, idx = np.unique(key, return_inverse=True)
        order = np.argsort(flows["hour"], kind="stable")
        self.hour = flows["hour"][order]
        put = lambda x: torch.from_numpy(np.ascontiguousarray(x)).to(device)
        self.idx = put(idx[order])
        self.val = put(np.stack([np.log1p(flows["flows"]) / 8, np.log1p(flows["bytes"]) / 20, flows["tcp"]], 1)[order].astype(np.float32))
        self.keys = put(self.ukeys)
        self.reset()

    def reset(self):
        self.ptr = 0
        self.last = torch.full((len(self.keys),), -1e9, device=self.keys.device)
        self.cur = torch.zeros(len(self.keys), 3, device=self.keys.device)

    def advance(self, now):
        """Make every hour that ended at or before `now` visible."""
        end = int(np.searchsorted(self.hour, int(now // 3600), side="left"))
        if end > self.ptr:
            i = self.idx[self.ptr:end]
            # within a block later hours overwrite earlier ones; walk hour by hour to stay deterministic
            hrs = self.hour[self.ptr:end]
            cuts = np.flatnonzero(np.diff(hrs)) + 1
            for a, b in zip(np.r_[0, cuts], np.r_[cuts, len(hrs)]):
                self.cur[i[a:b]] = self.val[self.ptr + a:self.ptr + b]
                self.last[i[a:b]] = float((hrs[a] + 1) * 3600)
            self.ptr = end

    def features(self, a, b, now):
        k = a * self.nb + b
        i = torch.searchsorted(self.keys, k).clamp_(max=len(self.keys) - 1)
        w = torch.where(self.keys[i] == k, torch.exp(-(now - self.last[i]).clamp(min=0) / 21600), 0.0)
        return torch.cat([w[..., None], self.cur[i] * w[..., None]], -1)
