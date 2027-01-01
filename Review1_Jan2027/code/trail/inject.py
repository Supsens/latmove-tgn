"""LANL-Chains: multi-hop attacks with exact ground-truth paths, planted in real LANL traffic.

Six strategies, written down before any model was scored on them. They differ in how the intruder
picks credentials, targets and pace. None is ever shown to the model during fitting.
"""
from collections import defaultdict
import numpy as np
from .stream import Stream

STRATEGIES = {
    "admin_theft": "One stolen high-access account is used from a machine it never uses, hopping to new servers.",
    "credential_switch": "At every hop the intruder switches to another account recently seen on that machine.",
    "pass_the_hash": "A local account's NTLM hash is replayed to machines that account has not visited.",
    "fan_out": "At every hop the intruder probes several machines and continues from one of them.",
    "low_and_slow": "Same as admin theft, but with 1 to 4 hours between hops.",
    "mimic": "Only machines the stolen account already visits are used, to blend in. The hardest case.",
}


class Landscape:
    """What an intruder could learn from the previous 24 hours of real traffic (unique credential, source, destination)."""

    def __init__(self, triples, host_ok):
        key = triples[host_ok[triples[:, 1]] & host_ok[triples[:, 2]]]
        self.on_host, self.visits = defaultdict(set), defaultdict(set)
        for a, b, c in key[:, :3].tolist():
            self.on_host[b].add(a); self.on_host[c].add(a); self.visits[a].add(c)
        self.workstations = np.unique(key[:, 1])
        n_dst = {a: len(v) for a, v in self.visits.items()}
        cut = np.quantile(list(n_dst.values()), 0.99)
        self.admins = np.array([a for a, k in n_dst.items() if k >= cut])
        v, c = np.unique(key[:, 2], return_counts=True)
        self.servers = v[np.argsort(-c)][: max(50, len(v) // 10)]


def triples_of(st, lo, hi):
    return np.unique(np.stack([st.cred[lo:hi], st.src[lo:hi], st.dst[lo:hi]], 1).astype(np.int64), axis=0)


def plan_attack(g, strat, hops, t, land, user_ok, ntlm, kerb, start=None, gap=None):
    """Choose foothold, credentials and route. Returns (path, side): lists of (t, src, dst, cred, manner)."""
    humans = [a for a in land.admins if user_ok[a]]
    for _ in range(400):
        host = int(g.choice(land.workstations)) if start is None else int(start)
        local = [a for a in land.on_host[host] if user_ok[a]]
        if strat in ("credential_switch", "pass_the_hash"):
            if not local:
                start = None; continue
            cred = int(g.choice(local))
        else:
            cred = int(g.choice(humans))
            if strat == "mimic" and len(land.visits[cred] - {host}) < hops + 1:
                continue
            if strat != "mimic" and cred in land.on_host[host]:
                continue
        break
    seen, path, side = {host}, [], []
    m = kerb if strat in ("admin_theft", "low_and_slow", "mimic") and g.random() < .5 else ntlm
    for _ in range(hops):
        if gap is not None:
            t += max(1, int(g.integers(int(gap * .7), int(gap * 1.3) + 1)))
        else:
            t += int(g.integers(3600, 4 * 3600)) if strat == "low_and_slow" else int(g.integers(30, 900))
        pool = (np.array(sorted(land.visits[cred])) if strat == "mimic" else
                np.array([x for x in land.servers if x not in land.visits[cred]]) if strat == "pass_the_hash" else land.servers)
        pool = pool[~np.isin(pool, list(seen))]
        if strat == "fan_out":
            for probe in g.choice(pool, min(4, len(pool)), replace=False):
                side.append((t + int(g.integers(1, 20)), host, int(probe), cred, m)); seen.add(int(probe))
            t += 25
            pool = pool[~np.isin(pool, list(seen))]
        nxt = int(g.choice(pool))
        path.append((t, host, nxt, cred, m)); seen.add(nxt); host = nxt
        if strat == "credential_switch":
            local = [a for a in land.on_host[host] if user_ok[a] and a != cred]
            cred = int(g.choice(local)) if local else cred
    return path, side


def plant(st, host_names, cred_names, days, per_day=12, seed=7):
    """Return a new Stream with attacks added, plus the list of campaigns (ground truth)."""
    g = np.random.default_rng(seed)
    host_ok = np.array([n.startswith("C") for n in host_names])
    user_ok = np.array([n.startswith("U") for n in cred_names])
    manner = {n: k for k, n in enumerate(st.meta["manner"])}
    ntlm = manner["NTLM / Network"]; kerb = manner["Kerberos / Network"]
    names, rows, camps = list(STRATEGIES), [], []
    for day in days:
        lo, hi = np.searchsorted(st.t, [(day - 1) * 86400, day * 86400])
        land = Landscape(triples_of(st, lo, hi), host_ok)
        for k in range(per_day):
            strat, hops = names[k % len(names)], int(g.integers(3, 7))
            path, side = plan_attack(g, strat, hops, day * 86400 + int(g.integers(0, 20 * 3600)), land, user_ok, ntlm, kerb)
            cid = len(camps)
            camps.append(dict(id=cid, strategy=strat, day=int(day), hops=hops, path=path, side=side))
            rows += [(*r, cid, o + 1) for o, r in enumerate(path)] + [(*r, cid, 0) for r in side]
    R = np.array(rows, np.int64)
    t = np.r_[st.t, R[:, 0]]
    o = np.argsort(t, kind="stable")
    join = lambda a, b: np.r_[a, b][o]
    n0 = len(st.t)
    new = Stream(t[o], join(st.src, R[:, 1]), join(st.dst, R[:, 2]), join(st.cred, R[:, 3]), np.r_[st.cats, R[:, 4:5]][o], st.n_host, st.n_cred, st.cat_sizes,
                 y=join(np.zeros(n0, int), np.ones(len(R), int)), flows=st.flows,
                 meta={**st.meta, "n": join(st.meta["n"], np.ones(len(R), int)), "camp": join(np.full(n0, -1), R[:, 5]), "order": join(np.zeros(n0, int), R[:, 6]),
                       "red_old": join(st.y, np.zeros(len(R), int)), "name": "LANL-Chains"})
    return new, camps
