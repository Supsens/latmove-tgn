"""Agent swarms planted in real LANL traffic.

A swarm is one attack split among several short-lived agents. What an agent steals is shared outside the network
(in the July 2026 Hugging Face intrusion, on a hidden message board), so the login graph has no edge between agents.
Only login records are simulated. The number of logins is fixed while the number of agents changes, so a difference in
detection can only come from the split.
"""
import numpy as np
from .inject import Landscape, triples_of
from .stream import Stream

MODES = {
    "message_board": "Each agent has its own machine, its own stolen account and its own targets. Nothing links the agents.",
    "shared_key": "Every agent uses the same stolen high-access account, each from its own machine.",
    "same_target": "Each agent has its own machine and account, but all end at the same three servers.",
    "fresh_machines": "Every agent joins under a machine name never seen before and uses the same stolen account.",
    "one_machine": "Every agent works from the same machine with its own stolen account, as the LANL red team did.",
    "mimic": "Each agent repeats a login that its account already made the day before. Nothing is unusual.",
}
SPLIT = (1, 2, 4, 8, 12, 24)
MIN, HOUR, DAY = 60, 3600, 86400


def cells(steps=24, length=30 * MIN):
    """The fixed test plan: split (3 ways of sharing x 6 splits), size, pace, and two special cases."""
    c = [dict(mode=m, agents=a, steps=steps, length=length, part="split") for m in ("message_board", "shared_key", "same_target") for a in SPLIT]
    c += [dict(mode="message_board", agents=k, steps=k, length=length, part="size") for k in (6, 12, 48)]
    c += [dict(mode="message_board", agents=steps, steps=steps, length=q, part="pace") for q in (5 * MIN, 3 * HOUR, 12 * HOUR)]
    return c + [dict(mode=m, agents=steps, steps=steps, length=length, part="special") for m in ("fresh_machines", "one_machine", "mimic")]


def plan_swarm(g, cell, t0, land, triples, user_ok, fresh, ntlm, kerb):
    """Rows (t, src, dst, cred, manner, agent, order), in time order."""
    mode, m, K = cell["mode"], cell["agents"], cell["steps"]
    per, manner = K // m, kerb if g.random() < .5 else ntlm                     # the agents are copies, so they share one tool
    when = np.sort(g.integers(0, cell["length"], (m, per)), 1) + int(t0)
    if mode == "mimic":
        rows = triples[user_ok[triples[:, 0]]]; rows = rows[g.choice(len(rows), K, replace=False)]
        return sorted((int(when[a, 0]), int(s), int(d), int(u), manner, a, 1) for a, (u, s, d) in enumerate(rows))
    admins = np.array([a for a in land.admins if user_ok[a]])
    for _ in range(200):
        foot = np.repeat(g.choice(land.workstations), m) if mode == "one_machine" else g.choice(fresh if mode == "fresh_machines" else land.workstations, m, replace=False)
        local = set().union(*[land.on_host.get(int(h), set()) for h in foot])
        if mode in ("shared_key", "fresh_machines"):
            key = int(g.choice(admins)); loot = [key] * m
            if key in local: continue
        else:                                                                    # accounts stolen on other machines and posted for everybody
            loot, pool = [], g.permutation(land.workstations)
            for h in pool:
                own = [a for a in land.on_host.get(int(h), ()) if user_ok[a] and a not in local and a not in loot]
                if own: loot.append(int(g.choice(sorted(own))))
                if len(loot) == m: break
        break
    spare = g.permutation(land.servers[~np.isin(land.servers, foot)])
    goal, mid = spare[:3], iter(spare[3:] if mode == "same_target" else spare)
    rows = []
    for a in range(m):
        here = int(foot[a])
        for o in range(per):
            there = int(goal[a % 3]) if mode == "same_target" and o == per - 1 else int(next(mid))
            rows.append((int(when[a, o]), here, there, loot[a], manner, a, o + 1)); here = there
    return sorted(rows)


def plant_swarms(st, host_names, cred_names, days, repeats, seed=11, plan=None):
    """Add `repeats` swarms per cell, spread evenly over `days`. They may overlap in time: each is later judged alone."""
    g, plan = np.random.default_rng(seed), plan or cells()
    host_ok = np.array([n.startswith("C") for n in host_names]); user_ok = np.array([n.startswith("U") for n in cred_names])
    manner = {n: k for k, n in enumerate(st.meta["manner"])}; ntlm, kerb = manner["NTLM / Network"], manner["Kerberos / Network"]
    fresh = np.setdiff1d(np.flatnonzero(host_ok), np.union1d(np.unique(st.src), np.unique(st.dst)))
    todo = [dict(c, repeat=r) for r in range(repeats) for c in plan]; day = np.resize(days, len(todo)); g.shuffle(day)
    end, rows, out = float(st.t[-1]), [], []
    for d in days:
        tri = triples_of(st, *np.searchsorted(st.t, [(d - 1) * DAY, d * DAY])); land = Landscape(tri, host_ok)
        tri = tri[host_ok[tri[:, 1]] & host_ok[tri[:, 2]] & (tri[:, 1] != tri[:, 2])]
        for k in np.flatnonzero(day == d):
            c = todo[k]; t0 = int(g.integers(d * DAY, min((d + 1) * DAY, end) - c["length"]))
            r = plan_swarm(g, c, t0, land, tri, user_ok, fresh, ntlm, kerb)
            out.append(dict(c, id=len(out), day=int(d), t0=r[0][0], t1=r[-1][0], rows=r)); rows += [(*q, len(out) - 1) for q in r]
    R = np.array(rows, np.int64); t = np.r_[st.t, R[:, 0]]; o = np.argsort(t, kind="stable"); n0 = len(st.t)
    join = lambda a, b: np.r_[a, b][o]
    new = Stream(t[o], join(st.src, R[:, 1]), join(st.dst, R[:, 2]), join(st.cred, R[:, 3]), np.r_[st.cats, R[:, 4:5]][o], st.n_host, st.n_cred, st.cat_sizes,
                 y=join(st.y, np.zeros(len(R), int)), flows=None,
                 meta={**st.meta, "n": join(st.meta["n"], np.ones(len(R), int)), "camp": join(np.full(n0, -1), R[:, 7]), "agent": join(np.full(n0, -1), R[:, 5]),
                       "order": join(np.zeros(n0, int), R[:, 6]), "name": "LANL-Swarms"})
    return new, out
