"""Swarm experiments. Every planted swarm is judged alone: the detector first sees real traffic only, then real traffic plus that one swarm.

Level 1 is path evidence (evidence.py), level 2 the swarm watch (swarm.py). Two baselines use the record rule of level 2 without the
neural network: they count logins from an account on a machine where it was never seen before.
"""
import copy
import numpy as np
from .calibrate import discount_all
from .cases import CaseBook
from .evidence import EvidenceFlow
from .exp_lanl import START, VAL
from .swarm import SwarmWatch
HOUR, DAY, DELAYS, HOLD = 3600, 86400, (0, 60, 300, 900), 7200


def discounted(p, st, repeat, prior):
    """p-values after the repeat discount, as in the main experiment (events before VAL stay at 1)."""
    out, k = np.ones_like(p), int(np.searchsorted(st.t, VAL))
    out[k:], _ = discount_all(p[k:], st.t[k:], st.src[k:], st.cred[k:], st.n_host, st.n_cred, repeat, prior or np.inf)
    return out


def fork(flow):
    f = copy.copy(flow)
    for k in ("Wh", "Wu", "Th", "Tu", "Ph", "Pu"):
        setattr(f, k, getattr(flow, k).copy())
    return f


def path_layer(st, camps, e_all, e_cond, B, flow, follow=HOUR, limit=64):
    """Runs the evidence flow on real traffic, and for each swarm again from its first login with only that swarm added."""
    camp, start = st.meta["camp"], int(np.searchsorted(st.t, VAL))
    bg = np.flatnonzero(camp[start:] < 0) + start; tb = st.t[bg]
    push = lambda f, i: f.push(st.t[i], st.src[i], st.dst[i], st.cred[i], e_all[i], e_cond[i])
    f, before, done, out = EvidenceFlow(st.n_host, st.n_cred, B, **flow), np.full(len(bg), -1, np.int64), 0, []
    for c in sorted(camps, key=lambda c: c["t0"]):
        k = int(np.searchsorted(tb, c["t0"]))
        if k > done:
            _, _, before[done:k] = push(f, bg[done:k]); done = k
        i = np.arange(*np.searchsorted(st.t, [c["t0"], c["t1"] + follow])); i = i[(camp[i] < 0) | (camp[i] == c["id"])]
        g, base = fork(f), f.n; _, alarm, parent = push(g, i)
        row = lambda q: int(i[q - base]) if q >= base else int(bg[q])

        def trail(q):
            r = [q + base]
            while len(r) < limit:
                p = parent[r[-1] - base] if r[-1] >= base else before[r[-1]]
                if p < 0: break
                r.append(int(p))
            return [(k, int(st.src[k]), int(st.dst[k]), int(st.cred[k])) for k in map(row, r[::-1])]

        book, sup, hits, first = CaseBook(), np.maximum(e_all[i], e_cond[i]), set(), None
        for q in np.flatnonzero(alarm | (sup >= book.level)):
            k, t = int(i[q]), float(st.t[i[q]])
            if alarm[q]:
                rows = trail(int(q)); mine = [r[0] for r in rows if camp[r[0]] == c["id"]]
                if mine:
                    hits |= set(mine); first = t if first is None else first
                book.alarm(k, t, rows)
            else:
                book.follow(k, t, int(st.src[k]), int(st.dst[k]), int(st.cred[k]))
        cs = [q["steps"] for q in book.cases if any(camp[r] == c["id"] for r in q["steps"])] if first is not None else []
        out.append(dict(id=c["id"], caught=first is not None, t_alarm=first, on_trails=len(hits), in_cases=sum(camp[r] == c["id"] for s in cs for r in s), case_rows=sum(map(len, cs)),
                        alarms=int(alarm.sum()), done_before=int(sum(r[0] <= first for r in c["rows"])) if first is not None else None))
    return sorted(out, key=lambda r: r["id"])


def first_pairs(st, camps):
    """Joint p-value of the baseline: 0 for the first login of an account from a machine, else 1. Planted swarms do not hide each other's novelty."""
    camp = st.meta["camp"]; key = st.cred.astype(np.int64) * st.n_host + st.src; out = np.ones(len(st))
    b = np.flatnonzero(camp < 0); known, at = np.unique(key[b], return_index=True); out[b[at]] = 0.0
    m = np.flatnonzero(camp >= 0); k = np.minimum(np.searchsorted(known, key[m]), len(known) - 1); old = (known[k] == key[m]) & (st.t[b[at[k]]] < st.t[m])
    _, first = np.unique(camp[m].astype(np.int64) * (int(key.max()) + 1) + key[m], return_index=True); new = np.zeros(len(m), bool); new[first] = True
    out[m[new & ~old]] = 0.0
    return out


def swarm_layer(st, camps, joint, N, start=START, log=None):
    """Level 2. Returns one record per swarm and the watch after one pass over real traffic alone (its cases are the harmless ones and the red team)."""
    camp, s0 = st.meta["camp"], int(np.searchsorted(st.t, start)); bg = np.flatnonzero(camp[s0:] < 0) + s0; tb = st.t[bg]
    w, done, out = SwarmWatch(N, st.n_host, st.n_cred), 0, []; push = lambda w, i: w.push(i, st.t[i], st.src[i], st.cred[i], joint[i])
    for n, c in enumerate(sorted(camps, key=lambda c: c["t0"])):
        k = int(np.searchsorted(tb, c["t0"]))
        if k > done:
            push(w, bg[done:k]); done = k
        i = np.arange(*np.searchsorted(st.t, [c["t0"], c["t1"] + HOUR])); i = i[(camp[i] < 0) | (camp[i] == c["id"])]
        g = copy.deepcopy(w); g.cases = g.cases[-1:]; push(g, i); out.append(judge(st, c, g, joint, i))
        if log and n % 100 == 99:
            log("  swarm watch", n + 1, "of", len(camps))
    push(w, bg[done:])
    return sorted(out, key=lambda r: r["id"]), w


def judge(st, c, g, joint, i):
    """Caught = an alarm at which at least half of the counted logins belong to the swarm."""
    camp, me = st.meta["camp"], c["id"]; mine = lambda r: camp[r] == me; r = dict(id=me, caught=False)
    for q in g.cases:
        a = next((a for a in q["alarms"] if mine(np.array(a["members"])).mean() >= .5), None)
        if a is None:
            continue
        steps, core = np.array(sorted(q["steps"])), np.array(sorted(q["core"]))
        r.update(caught=True, kind=a["kind"], value=a["value"], line=a["line"], t_alarm=a["t"], done_before=int(sum(x[0] <= a["t"] for x in c["rows"])), members=len(a["members"]), member_purity=float(mine(np.array(a["members"])).mean()),
                 listed=int(mine(steps).sum()), purity=float(mine(steps).mean()), rows=len(steps), core=len(core), core_listed=int(mine(core).sum()), stop=stop(st, c, a["t"], q["core"], joint, g.cut[1], i), cost=cost(st, c, a["t"], q["core"], joint, g.cut[1], i))
        break
    return r


def stop(st, c, t_alarm, core, joint, cut, i):
    """Steps of the swarm that a response prevents, by delay. lock: accounts that an alarm counted cannot log in, from `delay` after that alarm.
    isolate: also no login from their source machines. check: for two hours every login below the cut needs a second factor, which a thief does not have.
    An agent that is stopped once makes no later step, because it never reached the next machine."""
    rows = i[st.meta["camp"][i] == c["id"]]; agent = st.meta["agent"]; out = {}
    when_u, when_s = {}, {}
    for r, t in core.items():
        u, s = int(st.cred[r]), int(st.src[r]); when_u[u], when_s[s] = min(t, when_u.get(u, 9e18)), min(t, when_s.get(s, 9e18))
    for d in DELAYS:
        for name in ("lock", "isolate", "check", "lock+check"):
            dead, n = set(), 0
            for r in rows:
                t, a = st.t[r], int(agent[r])
                hit = ("lock" in name or name == "isolate") and t > when_u.get(int(st.cred[r]), 9e18) + d or name == "isolate" and t > when_s.get(int(st.src[r]), 9e18) + d or "check" in name and t_alarm + d < t <= t_alarm + HOLD and joint[r] <= cut
                if a in dead or hit:
                    dead.add(a); n += 1
            out[f"{name}|{d}"] = n
    return out


def cost(st, c, t_alarm, core, joint, cut, i):
    """What the response costs harmless users in the hour after the alarm."""
    b = i[(st.meta["camp"][i] < 0) & (st.t[i] > t_alarm) & (st.t[i] <= t_alarm + HOUR)]; r = np.array(sorted(core)); own = {int(x[3]) for x in c["rows"]}
    u, s = np.unique(st.cred[r]), np.unique(st.src[r]); held = b[joint[b] <= cut]
    return dict(logins=int(len(b)), locked=int(np.isin(st.cred[b], u).sum()), isolated=int((np.isin(st.cred[b], u) | np.isin(st.src[b], s)).sum()), checked=int(len(held)), checked_accounts=int(len(np.unique(st.cred[held]))),
                accounts=int(len(u)), wrong_accounts=int(len(set(u.tolist()) - own)), machines=int(len(s)))


def quiet_days(st, w, span):
    """Cases of the watch on real traffic alone, per day, with and without red-team logins."""
    days = (span[1] - span[0]) / DAY; cs = [c for c in w.cases if span[0] <= c["opened"] < span[1]]; red = [c for c in cs if any(st.y[r] > 0 for r in c["steps"])]
    a, b = np.searchsorted(st.t, span); hours = {int(a["t"] // HOUR) for c in cs for a in c["alarms"]}
    return dict(days=days, cases=len(cs), cases_per_day=len(cs) / days, alarm_hours_per_day=len(hours) / days, red_cases=len(red), red_rows_in_cases=int(sum(st.y[r] > 0 for c in cs for r in c["steps"])), red_rows=int((st.y[a:b] > 0).sum()),
                kinds=[sum(any(x["kind"] == v for x in c["alarms"]) for c in cs) for v in (0, 1)], steps_median=float(np.median([len(c["steps"]) for c in cs] or [0])),
                cases_list=[dict(opened=c["opened"], steps=len(c["steps"]), kind=c["alarms"][0]["kind"], value=c["alarms"][0]["value"], line=c["alarms"][0]["line"], red=int(sum(st.y[r] > 0 for r in c["steps"]))) for c in cs])


def table(camps, res, key=lambda c: (c["part"], c["mode"], c["agents"], c["steps"], c["length"])):
    """Share of swarms caught and share of swarm logins listed, per cell."""
    rows = {}
    for c, r in zip(camps, res):
        rows.setdefault(key(c), []).append((r["caught"], r["in_cases"] / c["steps"]))
    return {k: (len(v), float(np.mean([q[0] for q in v])), float(np.mean([q[1] for q in v]))) for k, v in sorted(rows.items())}
