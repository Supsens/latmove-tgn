"""Evidence flow: turn per-event p-values into path-level alarms with a false-alarm budget.

Each login s -> d by credential u has p-values (small = surprising). A p-to-e calibrator g turns a p-value
into an e-value, whose mean is <= 1 when nothing unusual is happening. Hosts and credentials hold
non-negative "wealth" W. For event n:

    A_n = (1 + W_u) * e_all + W_s * e_cond

e_all averages every view. e_cond averages only the views that are valid once the source is known
(destination and manner). The "source given credential" view must not multiply W_s: servers collect wealth
as destinations, so a harmless but unusual login FROM a server would otherwise be over-counted.

A_n is then split between s, d and u with shares that sum to at most 1. If A_n >= B an alarm is raised and
A_n is discarded. If E[e_all | past, u] <= 1 and E[e_cond | past, s, u] <= 1 for harmless events, then
total wealth + B * (alarms so far) grows by at most 1 per event on average, so for any network shape

    E[number of alarms in the first n events] <= n / B.

With N events per day and a budget of k alarms per day, B = N / k. No attack labels are needed.
The recursion is of Shiryaev-Roberts type; see Rovatsos et al. (2020) and Shin et al. (e-detectors).
"""
import numpy as np

try:
    from numba import njit
except ImportError:                      # slower, same results; keeps the demo usable without numba
    def njit(**_):
        return lambda f: f


def p_to_e(p):
    """Parameter-free calibrator (mixture of k*p^(k-1) over k in [0,1]); integrates to 1 on (0,1]."""
    p = np.clip(np.asarray(p, dtype=np.float64), 1e-12, 1.0)
    lp = np.log(p)
    near = p > 1 - 1e-4
    with np.errstate(divide="ignore", invalid="ignore"):
        e = (1 - p + p * lp) / (p * lp * lp)
    return np.where(near, 0.5 + (1 - p) / 6, e)


@njit(cache=True)
def _flow(t, src, dst, cred, e, ec, Wh, Wu, Th, Tu, Ph, Pu, base, thr, fs, fd, fu, stake, tau, reset):
    """Process events in order. W* wealth, T* last touch, P* last evidence-bearing event; all updated in place."""
    n = len(t)
    A, parent, alarm = np.empty(n), np.full(n, -1, np.int64), np.zeros(n, np.bool_)
    for i in range(n):
        s, d, u = src[i], dst[i], cred[i]
        now = t[i]
        ws = Wh[s] * np.exp(-(now - Th[s]) / tau)
        wd = Wh[d] * np.exp(-(now - Th[d]) / tau)
        wu = Wu[u] * np.exp(-(now - Tu[u]) / tau) if u >= 0 else 0.0
        ee = 1.0 - stake + stake * e[i]
        eo = 1.0 - stake + stake * ec[i]
        a = (1.0 + wu) * ee + ws * eo
        A[i] = a
        prev = -1
        cs, cu = ws * eo, wu * ee
        if cs >= cu and ws > 1.0:
            prev = Ph[s]
        elif cu > cs and wu > 1.0:
            prev = Pu[u]
        parent[i] = prev
        ptr = base + i if max(ee, eo) > 1.0 else prev
        hit = a >= thr
        alarm[i] = hit
        keep = 0.0 if (hit and reset) else a
        Wh[s], Th[s], Ph[s] = fs * keep, now, ptr
        if u >= 0:
            Wu[u], Tu[u], Pu[u] = fu * keep, now, ptr
        if d != s:
            if fd * keep > wd:
                Ph[d] = ptr
            Wh[d], Th[d] = wd + fd * keep, now
        else:
            Wh[s] += fd * keep
    return A, alarm, parent


class EvidenceFlow:
    """Evidence state that can be fed a stream in pieces; pieces give the same result as one pass."""

    def __init__(self, n_host, n_cred, threshold, *, share=(0.4, 0.3, 0.3), stake=1.0, half_life=86400.0, reset=True):
        if min(share) < 0 or sum(share) > 1 + 1e-9:
            raise ValueError("shares must be non-negative and sum to at most 1")
        if not 0 <= stake <= 1:
            raise ValueError("stake must be in [0, 1]")
        nu = max(int(n_cred or 0), 1)
        self.Wh, self.Wu, self.Th, self.Tu = np.zeros(n_host), np.zeros(nu), np.zeros(n_host), np.zeros(nu)
        self.Ph, self.Pu = np.full(n_host, -1, np.int64), np.full(nu, -1, np.int64)
        self.threshold, self.n, self.now = float(threshold), 0, -np.inf
        self.share, self.stake, self.tau, self.reset = share, float(stake), half_life / np.log(2), bool(reset)

    def push(self, t, src, dst, cred, e, e_cond=None):
        t = np.asarray(t, np.float64)
        if len(t) and (np.any(np.diff(t) < 0) or t[0] < self.now):
            raise ValueError("events must be sorted by time")
        cred = np.full(len(t), -1, np.int64) if cred is None else np.asarray(cred, np.int64)
        fs, fd, fu = self.share
        out = _flow(t, np.asarray(src, np.int64), np.asarray(dst, np.int64), cred, np.asarray(e, np.float64),
                    np.asarray(e if e_cond is None else e_cond, np.float64), self.Wh, self.Wu, self.Th, self.Tu, self.Ph, self.Pu,
                    self.n, self.threshold, fs, fd, fu, self.stake, self.tau, self.reset)
        self.n += len(t)
        if len(t):
            self.now = t[-1]
        return out

    def host_evidence(self, now):
        return self.Wh * np.exp(-(now - self.Th) / self.tau)


def evidence_flow(t, src, dst, cred, e, n_host, n_cred, threshold, *, e_cond=None, **kw):
    """One pass over a time-ordered stream.

    Returns A (evidence at each event), alarm flags, and parent (previous evidence-bearing event or -1).
    e_cond defaults to e, which is correct when no view describes the source itself.
    share = fractions given to (source host, destination host, credential).
    """
    return EvidenceFlow(n_host, n_cred, threshold, **kw).push(t, src, dst, cred, e, e_cond)


def trace(i, parent, limit=64):
    """Follow parents back from event i; returns event ids oldest first."""
    out = [int(i)]
    while parent[out[-1]] >= 0 and len(out) < limit:
        out.append(int(parent[out[-1]]))
    return out[::-1]
