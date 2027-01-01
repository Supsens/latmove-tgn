"""Swarm watch (level 2): many unusual logins that have nothing in common.

Path evidence (evidence.py) needs at least three linked logins before it can raise an alarm. Agents that trade stolen accounts
outside the network can make one or two logins each, so no path ever forms. Two counters look at the whole network instead:

    scattered    the largest number of odd logins in 30 minutes whose machines and accounts are all different
    shared key   the largest number of machines from which one account made odd logins in 30 minutes

"Odd" depends on the size of the network only: Fisher's method joins the three p-values of a login into one, and the cut is where
chance alone would give RATES odd logins an hour (1 for the first counter, 10 for the second).

Record rule: a counter raises an alarm when it beats its own record over the n most similar hours of the last week. Similar means
about the same number of logins, so nights are compared with nights. If the current hour and those n hours are exchangeable, one
counter does this by chance in at most 1 of n + 1 hours, whatever the traffic looks like. Two counters therefore give at most
48 / (n + 1) false alarms a day on average: 0.66 for n = 72. Nothing is trained and no attack label is used.
"""
import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(**_):
        return lambda f: f

HOUR, DAY = 3600, 86400
WINDOW, SIMILAR, WEEK, RATES = 1800, 72, 168, (1.0, 10.0)
KINDS = ("scattered", "shared key")


def fisher(p):
    """One p-value from several independent ones (columns): chi-square tail with 2k degrees of freedom."""
    p = np.clip(np.atleast_2d(np.asarray(p, np.float64)), 1e-12, 1.0); k = p.shape[1]
    s = -np.log(p).sum(1); term, tot = np.ones_like(s), np.ones_like(s)
    for j in range(1, k):
        term = term * s / j; tot = tot + term
    return np.minimum(np.exp(-s) * tot, 1.0)


def cuts(events_per_day, rates=RATES):
    """Largest joint p-value that still counts as odd, for each counter."""
    return tuple(min(r * 24.0 / max(events_per_day, 1.0), 0.05) for r in rates)


@njit(cache=True)
def _counters(t, src, cred, p, first, window, c1, c2, nh, nu):
    """Counter values right after each row from `first` on. Rows are odd logins (p <= c2) in time order."""
    n = len(t); out = np.zeros((n - first, 2), np.int32)
    uh, uu, hits = np.full(nh, -1, np.int64), np.full(nu, -1, np.int64), np.zeros(nu, np.int64); lo = 0
    for i in range(first, n):
        while t[lo] <= t[i] - window:
            lo += 1
        k = np.arange(lo, i + 1); o = k[np.argsort(p[lo:i + 1], kind="mergesort")]; m = 0
        for j in o:                                                              # oddest first; cross out its machine and account
            if p[j] > c1:
                break
            if uh[src[j]] != i and uu[cred[j]] != i:
                uh[src[j]] = uu[cred[j]] = i; m += 1
        out[i - first, 0] = m
        best = 0
        for a in range(lo, i + 1):                                               # different machines of the account that just logged in
            if cred[a] == cred[i]:
                new = 1
                for b in range(lo, a):
                    if cred[b] == cred[a] and src[b] == src[a]:
                        new = 0; break
                best += new
        out[i - first, 1] = best
    return out


def counters(t, src, cred, p, cut, first=0, window=WINDOW, n_host=None, n_cred=None):
    """Both counters after each odd login. Rows must be sorted by time and satisfy p <= cut[1]."""
    a = lambda v: np.asarray(v, np.int64)
    if len(t) <= first:
        return np.zeros((0, 2), np.int32)
    return _counters(np.asarray(t, np.float64), a(src), a(cred), np.asarray(p, np.float64), int(first), float(window), cut[0], cut[1],
                     int(n_host or np.max(src) + 1), int(n_cred or np.max(cred) + 1))


def group(t, src, cred, p, cut, i, kind, window=WINDOW):
    """Rows that make up a counter at row i, oldest first."""
    k = np.arange(np.searchsorted(t[:i + 1], t[i] - window, side="right"), i + 1)
    if kind == 1:
        return k[cred[k] == cred[i]].tolist()
    us, uu, out = set(), set(), []
    for j in k[np.argsort(p[k], kind="stable")]:
        if p[j] <= cut[0] and src[j] not in us and cred[j] not in uu:
            us.add(src[j]); uu.add(cred[j]); out.append(int(j))
    return sorted(out)


def record(logins, peaks, hour, activity, similar=SIMILAR, week=WEEK):
    """Largest counter values in the `similar` most similar hours among the `week` hours before `hour`; also how many hours were used.

    logins[h], peaks[h]: number of logins and counter peaks of every complete hour."""
    h = np.arange(max(0, hour - week), hour); h = h[logins[h] >= 0]
    if not len(h):
        return np.full(2, np.inf), 0
    h = h[np.argsort(np.abs(np.log(np.maximum(logins[h], 1)) - np.log(max(activity, 1))), kind="stable")[:similar]]
    return peaks[h].max(0).astype(float), len(h)


class SwarmWatch:
    """Online version. Feed it all logins in time order, in pieces of any size; the pieces do not change the result.

    history: (first hour, logins per hour, counter peaks per hour) of the days before, or None to start empty.
    least: no alarm before this many hours are known. Until `similar` hours are known, the bound is 48 / (known hours + 1) a day.
    floor: smallest count that may raise an alarm (0 in the experiments; the prototype uses 3, for very small networks).
    A case is one alarm with everything that belongs to it. It stays open for one window after its last alarm."""

    def __init__(self, events_per_day, n_host, n_cred, history=None, similar=SIMILAR, least=SIMILAR, floor=0):
        self.cut, self.nh, self.nu, self.similar, self.least, self.floor = cuts(events_per_day), int(n_host), int(n_cred), similar, least, floor
        h0, logins, peaks = history or (None, [], [])
        self.h0, self.logins, self.peaks = h0, [float(x) for x in logins], [tuple(int(v) for v in x) for x in peaks]
        self.rows, self.recent, self.cases = np.zeros((0, 6)), np.zeros(0), []
        self.now, self.line, self.known, self.busy = (0, 0), (np.inf, np.inf), 0, 0.0

    def push(self, ids, t, src, cred, p, known=None):
        """ids: number of the first login, or one number per login. p: joint p-value of each login (see fisher).
        known: True for logins that are known to be an attack (a drill, a confirmed case). They can raise an alarm, but the record of
        normal hours is counted without them, so one attack does not hide the next. The experiments do not use this.
        Returns the cases that were opened or extended."""
        t = np.asarray(t, np.float64)
        if not len(t):
            return []
        ids = np.arange(ids, ids + len(t)) if np.ndim(ids) == 0 else np.asarray(ids)
        odd = np.flatnonzero(np.asarray(p) <= self.cut[1]); new = np.c_[t[odd], np.asarray(src)[odd], np.asarray(cred)[odd], np.asarray(p)[odd], ids[odd], np.zeros(len(odd)) if known is None else np.asarray(known)[odd]].reshape(-1, 6)
        old = self.rows[self.rows[:, 0] > t[0] - WINDOW]; a = np.r_[old, new]; self.recent = np.r_[self.recent, t]
        T, S, U, P, I = a[:, 0], a[:, 1].astype(np.int64), a[:, 2].astype(np.int64), a[:, 3], a[:, 4].astype(np.int64)
        x = counters(T, S, U, P, self.cut, len(old), WINDOW, self.nh, self.nu); y = self._normal(a, len(old), x)
        hour = (t // HOUR).astype(np.int64); at_hour = (new[:, 0] // HOUR).astype(np.int64); done, touched = 0, {}
        for h in np.unique(hour):
            if self.h0 is None:
                self.h0 = int(h)
            c = int(h) - self.h0
            while len(self.logins) <= c:
                self.logins.append(0.0); self.peaks.append((0, 0))
            past = np.array(self.logins[:c]), np.array(self.peaks[:c]).reshape(-1, 2)
            for j in np.flatnonzero(at_hour == h):
                k, now = len(old) + j, T[len(old) + j]
                self.busy = self._busy(now); self.line, self.known = record(*past, c, self.busy, self.similar)
                self.now = (int(x[j, 0]), int(x[j, 1])); self.peaks[c] = tuple(max(a, int(b)) for a, b in zip(self.peaks[c], y[j]))
                hit = [v for v in (0, 1) if self.known >= self.least and self.now[v] > self.line[v] and self.now[v] >= self.floor]
                q = self._open(now, S, U, I, k, [(v, group(T, S, U, P, self.cut, k, v)) for v in hit]) if hit else self._follow(now, S[k], U[k], I[k])
                if q is not None:
                    touched[id(q)] = q
            end = int(np.searchsorted(hour, h, side="right")); self.logins[c] += end - done; done = end
        self.rows, self.recent = a[T > t[-1] - WINDOW], self.recent[self.recent > t[-1] - HOUR]
        return list(touched.values())

    def _normal(self, a, first, x):
        """The counters for the record: the same as x, but without the logins that are known to be an attack."""
        k = np.flatnonzero(a[:, 5] == 0)
        if len(k) == len(a):
            return x
        y, f, b = np.zeros_like(x), int(np.searchsorted(k, first)), a[k]
        y[k[f:] - first] = counters(b[:, 0], b[:, 1], b[:, 2], b[:, 3], self.cut, f, WINDOW, self.nh, self.nu)
        return y

    def _busy(self, now):
        """Logins in the hour up to now. Right after a start, the hourly table stands in for logins that were not fed one by one."""
        n = int(np.searchsorted(self.recent, now, side="right") - np.searchsorted(self.recent, now - HOUR, side="right")); c = int(now // HOUR) - self.h0
        return max(n, self.logins[c - 1] * (1 - now % HOUR / HOUR) if 0 < c <= len(self.logins) else 0)

    def _open(self, now, S, U, I, k, hits):
        c = self.cases[-1] if self.cases and now - self.cases[-1]["updated"] <= WINDOW else None
        if c is None:
            c = dict(first=int(I[k]), opened=float(now), steps={}, core={}, alarms=[], accounts=set(), scattered=False); self.cases.append(c)
        c["updated"] = float(now)
        for v, g in hits:
            c["alarms"].append(dict(row=int(I[k]), t=float(now), kind=v, value=self.now[v], line=float(self.line[v]), hours=self.known, busy=float(self.busy), members=[int(I[r]) for r in g]))
            for r in g:                                                             # core: the logins that were counted
                c["core"].setdefault(int(I[r]), float(now))
            if v == 0:                                                              # all odd logins since the first counted one
                c["scattered"] = True; g = range(g[0], k + 1)
            else:
                c["accounts"].add(int(U[k]))
            for r in g:
                c["steps"].setdefault(int(I[r]), float(now))
        return c

    def _follow(self, now, s, u, row):
        """While a case is open, later odd logins join it: all of them if the swarm is scattered, else those with a listed account."""
        c = self.cases[-1] if self.cases else None
        if c is None or now - c["updated"] > WINDOW or not (c["scattered"] or int(u) in c["accounts"]):
            return None
        c["steps"].setdefault(int(row), float(now)); return c
