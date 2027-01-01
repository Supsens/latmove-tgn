"""Streaming conformal calibration: surprise -> p-value, using only earlier scores."""
import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(**_):
        return lambda f: f


def rolling_p(score, t, group=None, window=86400.0 * 3, step=3600.0, warm=0.0, min_ref=2000, ref=None):
    """p = (1 + #{reference >= score}) / (1 + n), reference = same-group scores in the preceding window.

    Recomputed once per `step` seconds; a block never sees its own scores. Events before `warm`
    (the fitting period) get p = 1 because the model was trained on them. Groups with fewer than
    `min_ref` references fall back to the pooled reference. `ref` (optional mask): rows that may serve as
    references; planted attacks are kept out of them, so that each one is tested as if it were alone.
    """
    score, t, use = np.asarray(score, np.float32), np.asarray(t), ref
    group = np.zeros(len(t), np.int64) if group is None else np.asarray(group)
    p = np.ones(len(t))
    start = int(np.searchsorted(t, warm))
    edges = np.arange(np.floor(t[start] / step) * step if start < len(t) else 0, t[-1] + step, step)
    for a in edges:
        i, j = max(int(np.searchsorted(t, a)), start), int(np.searchsorted(t, a + step))
        if i >= j:
            continue
        lo = int(np.searchsorted(t, a - window))
        ref, rg = score[lo:i], group[lo:i]
        if use is not None:
            ref, rg = ref[use[lo:i]], rg[use[lo:i]]
        if len(ref) == 0:
            continue
        pooled = None
        for g in np.unique(group[i:j]):
            at = np.flatnonzero(group[i:j] == g) + i
            r = ref[rg == g]
            if len(r) < min_ref:
                if pooled is None:
                    pooled = np.sort(ref)
                r = pooled
            else:
                r = np.sort(r)
            p[at] = (1 + len(r) - np.searchsorted(r, score[at], side="left")) / (1 + len(r))
    return p


@njit(cache=True)
def _discount(t, ent, p, C, T, tau, prior):
    n, B = len(t), C.shape[1]
    out = p.copy()
    for i in range(n):
        k = ent[i]
        if k < 0:
            continue
        f = np.exp(-(t[i] - T[k]) / tau); T[k] = t[i]
        b = min(B - 1, max(0, int(-np.log2(p[i]))))
        r = 0.0; m = 0.0
        for j in range(B):
            C[k, j] *= f; m += C[k, j]
            if j >= b:
                r += C[k, j]
        out[i] = min(1.0, max(p[i], 1.0 / (prior + m)) * (1.0 + r))
        C[k, b] += 1.0
    return out


class RepeatDiscount:
    """The r-th time the same machine or account does something equally odd, it counts 1/r as much: p' = min(1, p (1 + r)).

    r is a count that fades with the given half-life, over earlier events of the same entity with a p-value in the same
    or a smaller power-of-two bin. p' >= p, so an event never looks stranger than before, and a valid p stays valid.
    Without this, a busy machine that repeats one slightly odd action thousands of times multiplies its evidence.

    prior (optional): also use the entity's own history of m events, p' = max(p, 1 / (prior + m)) (1 + r). For a busy
    machine this is its own rank, (1 + r) / (prior + m). For a quiet one it only limits p to about 1 / prior.
    """

    def __init__(self, n_entity, half_life, prior=np.inf, bins=32):
        self.C, self.T, self.tau, self.prior = np.zeros((max(int(n_entity), 1), bins)), np.zeros(max(int(n_entity), 1)), half_life / np.log(2), float(prior or np.inf)

    def push(self, t, entity, p):
        return _discount(np.asarray(t, np.float64), np.asarray(entity, np.int64), np.asarray(p, np.float64), self.C, self.T, self.tau, self.prior)


def discount_all(p, t, src, cred, n_host, n_cred, half_life, prior=np.inf, states=None):
    """Source view is discounted per account; destination and manner views per source machine."""
    states = states or [RepeatDiscount(n_cred if v == 0 else n_host, half_life, prior) for v in range(p.shape[1])]
    return np.stack([states[v].push(t, cred if v == 0 else src, p[:, v]) for v in range(p.shape[1])], 1), states
