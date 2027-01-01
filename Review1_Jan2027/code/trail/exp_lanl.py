"""LANL: full stream, fitted only on hours before the red team starts (first red event: second 150,885).

Development days 2-7 may guide design. Days 8-29 are the final test.
"""
import json, os
import numpy as np
import torch
from . import baselines as bl
from .calibrate import discount_all, rolling_p
from .cases import build as build_cases
from .evidence import evidence_flow, p_to_e, trace
from .metrics import average_precision, roc_auc
from .tgn import Trail
from .train import fit, score

HOUR, DAY = 3600, 86400
FIT, VAL, START = 34 * HOUR, 38 * HOUR, 41 * HOUR
DEV, FINAL = (START, 8 * DAY), (8 * DAY, 30 * DAY)


def tiers(count, edges=(3, 30, 300, 3000)):
    return np.digitize(count, edges)


def groups(st, feat_out, feat_cred, machine):
    """Calibration groups: how active the source / credential has been so far, and whether it is a machine account."""
    m = machine[st.cred].astype(int)
    return tiers(feat_cred) * 2 + m, tiers(feat_out) * 2 + m


def running_counts(st):
    """Events per source host and per credential before each event (ties included; used for grouping only)."""
    def cum(x):
        o = np.argsort(x, kind="stable"); v = x[o]; f = np.r_[True, v[1:] != v[:-1]]
        pos = np.arange(len(v)); r = np.empty(len(v), np.int64); r[o] = pos - np.maximum.accumulate(np.where(f, pos, 0)); return r
    return cum(st.src), cum(st.cred)


def evidence_inputs(z, st, machine, window=3 * DAY, grouped=True, ref=None):
    """z columns: source view, destination view, manner view. Returns p-values, e_all, e_cond."""
    so, cu = running_counts(st)
    gu, gs = groups(st, so, cu, machine) if grouped else (None, None)
    p = np.stack([rolling_p(z[:, v], st.t, gu if v == 0 else gs, window=window, warm=FIT, ref=ref) for v in range(z.shape[1])], 1)
    return (p, *to_evidence(p, st))


def to_evidence(p, st, repeat=None, prior=None):
    """p-values to (e_all, e_cond). repeat = half-life in seconds of the repeat discount, or None for the first design."""
    if repeat:
        p = p.copy(); k = int(np.searchsorted(st.t, VAL)); p[k:], _ = discount_all(p[k:], st.t[k:], st.src[k:], st.cred[k:], st.n_host, st.n_cred, repeat, prior or np.inf)
    e = p_to_e(p); e[st.t < VAL] = 1.0
    return e.mean(1), e[:, 1:].mean(1)


GRID = [dict(share=s, half_life=h * 3600.0, stake=k) for s in ((.4, .3, .3), (.6, .1, .3), (.3, .6, .1)) for h in (6, 24) for k in (.5, 1.)]
BUDGETS = (5, 20, 50)


REPEATS = tuple((h, n) for h in (DAY, 3 * DAY) for n in (None, 1e5, 1e4))
RULE = ("calibration", "repeat", "prior", "share", "half_life", "stake", "ok", "excess", "coverage")
_JOB = None


def _try(task):
    st, p_by_cal = _JOB; cal, rep, prior = task; out = []
    A, C = to_evidence(p_by_cal[cal], st, rep, prior)
    for g in GRID:
        r = [cases(st, A, C, DEV, k, **g) for k in BUDGETS]; over = [q["alarms_per_day"] / k for q, k in zip(r, BUDGETS)]
        out.append(dict(calibration=cal, repeat=rep, prior=prior, **g, ok=max(over) <= 2, excess=float(np.mean(np.log(np.maximum(over, 1)))), coverage=float(np.mean([q["red_rows_on_paths"] / max(q["red_rows"], 1) for q in r])), runs=r))
    return out


def choose(st, p_by_cal, log=print):
    """Rule written in PLAN.md before the run: real alarm rate at most 2 x budget on days 2-7, then highest red-team coverage by alarm trails."""
    global _JOB
    import multiprocessing as mp, os
    from types import SimpleNamespace
    n = int(np.searchsorted(st.t, DEV[1]))                         # later days are cut off, so they cannot influence the choice
    _JOB = (SimpleNamespace(**{k: getattr(st, k)[:n] for k in ("t", "src", "dst", "cred", "y")}, n_host=st.n_host, n_cred=st.n_cred), {c: p[:n] for c, p in p_by_cal.items()})
    tasks, out = [(c, h, q) for c in p_by_cal for h, q in REPEATS], []
    key = lambda q: (q["ok"], q["coverage"] if q["ok"] else -q["excess"])
    pool = mp.get_context("fork").Pool(min(os.cpu_count(), 4)) if "fork" in mp.get_all_start_methods() else None
    for t, r in zip(tasks, pool.imap(_try, tasks) if pool else map(_try, tasks)):
        out += r; log(t, "best so far", {k: max(out, key=key)[k] for k in RULE})
    if pool:
        pool.close(); pool.join()
    _JOB = None
    return sorted(out, key=key, reverse=True)


def event_table(s, st, span):
    i = slice(*np.searchsorted(st.t, span))
    n, r = st.meta["n"][i], st.y[i]
    return dict(ap=average_precision(s[i], r, n), auc=roc_auc(s[i], r, n), events=int(n.sum()), red=int(r.sum()), rows=int(len(r)), red_rows=int((r > 0).sum()))


def host_days(s, st, span, budgets=(5, 10, 25, 50, 100)):
    """Analyst view: each day, review the k source hosts with the highest score. What did they uncover?"""
    i0, i1 = np.searchsorted(st.t, span); s, src, d, r = s[i0:i1], st.src[i0:i1].astype(np.int64), st.t[i0:i1] // DAY, st.y[i0:i1]
    key = d.astype(np.int64) * st.n_host + src
    u, inv = np.unique(key, return_inverse=True)
    top = np.full(len(u), -np.inf); np.maximum.at(top, inv, s)
    red = np.bincount(inv, r); day = u // st.n_host; out = {}
    rank = np.empty(len(u), int)
    for q in np.unique(day):
        k = np.flatnonzero(day == q); rank[k[np.argsort(-top[k], kind="stable")]] = np.arange(len(k))
    bad = red > 0
    for b in budgets:
        out[b] = dict(host_days_found=int((bad & (rank < b)).sum()), host_days=int(bad.sum()), red_events_covered=float(red[rank < b].sum() / max(red.sum(), 1)))
    out["median_rank"] = float(np.median(rank[bad]) + 1) if bad.any() else None
    return out


def cases(st, e_all, e_cond, span, per_day, **kw):
    """Run the real detector (with resets) and compare its alarms with the red-team labels."""
    i0, i1 = np.searchsorted(st.t, span)
    past = np.searchsorted(st.t, [span[0] - DAY, span[0]]); N = float(past[1] - past[0])
    B = max(N / per_day, 1.0)
    a = np.searchsorted(st.t, max(span[0] - DAY, VAL))
    sl = slice(a, i1)
    A, alarm, parent = evidence_flow(st.t[sl], st.src[sl], st.dst[sl], st.cred[sl], e_all[sl], st.n_host, st.n_cred, B, e_cond=e_cond[sl], **kw)
    hits = np.flatnonzero(alarm); hits = hits[hits + a >= i0]
    y = st.y[sl] > 0; true, red_steps, first = 0, set(), None
    for h in hits:
        steps = trace(h, parent); r = [x for x in steps if y[x]]
        if r:
            true += 1; red_steps.update(r); first = first if first is not None else float(st.t[a + h])
    sl2 = lambda v: v[sl]; live = alarm.copy(); live[: i0 - a] = False
    cs = build_cases(sl2(st.t), sl2(st.src), sl2(st.dst), sl2(st.cred), np.maximum(e_all[sl], e_cond[sl]), live, parent, trace)
    size = np.array([len(c["steps"]) for c in cs] or [0]); in_case = set().union(*[c["steps"] for c in cs]) if cs else set()
    days = (span[1] - span[0]) / DAY
    bad = np.flatnonzero(y & (np.arange(len(y)) + a >= i0))
    return dict(per_day=per_day, threshold=B, alarms=int(len(hits)), alarms_per_day=len(hits) / days, true_alarms=true, precision=true / max(len(hits), 1),
                red_rows_on_paths=len(red_steps), cases=len(cs), cases_per_day=len(cs) / days, true_cases=sum(any(y[k] for k in c["steps"]) for c in cs), red_rows_in_cases=int(sum(y[k] for k in in_case)),
                case_steps_median=float(np.median(size)), case_steps_p95=float(np.quantile(size, .95)), case_steps_max=int(size.max()), red_rows=int(len(bad)), first_red=float(st.t[a + bad[0]]) if len(bad) else None, first_true_alarm=first)


def encoder(st, device, seed, epochs=4, online_lr=0.0, batch=2048, log=print, **kw):
    torch.manual_seed(seed)
    m = Trail(st.n_host, st.n_cred, st.cat_sizes, seed=seed, **kw).to(device).attach(st, device)
    a, b = np.searchsorted(st.t, [FIT, VAL])
    hist = fit(m, st, a, b, epochs=epochs, batch=batch, seed=seed, log=log)
    return m, hist, score(m, st, batch=batch, online_lr=online_lr, online_from=b, seed=seed, log=log)


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def names(path):
    import polars as pl
    r = lambda f: pl.read_parquet(f"{path}/{f}.parquet").sort("id")["name"].to_list()
    return r("hosts"), r("users")


def chain_report(st, camps, surprise, alarm, parent, off=0):
    """How much of each planted path do the cases explain? Found = a case holds at least one of its steps."""
    k = slice(off, None); camp, order = st.meta["camp"][k], st.meta["order"][k]
    cs = build_cases(st.t[k], st.src[k], st.dst[k], st.cred[k], surprise, alarm, parent, trace)
    got, when, true, good, total = {c["id"]: set() for c in camps}, {}, 0, 0, 0
    for c in cs:
        hit = {int(camp[i]) for i in c["steps"] if camp[i] >= 0}; true += bool(hit)
        if hit:
            good += sum(camp[i] >= 0 for i in c["steps"]); total += len(c["steps"])
        for q in hit:
            got[q] |= {int(order[i]) for i in c["steps"] if camp[i] == q and order[i] > 0}; when[q] = min(when.get(q, 9e18), c["opened"])
    rows = [dict(id=c["id"], strategy=c["strategy"], hops=c["hops"], found=c["id"] in when, steps=len(got[c["id"]]), exact=len(got[c["id"]]) == c["hops"],
                 delay=when[c["id"]] - c["path"][0][0] if c["id"] in when else None) for c in camps]
    return rows, dict(alarms=int(alarm.sum()), cases=len(cs), true_cases=true, step_precision=float(good / max(total, 1)))


def chain_summary(rows):
    f = lambda r: dict(campaigns=len(r), detected=float(np.mean([x["found"] for x in r])), hops_recovered=float(sum(x["steps"] for x in r) / sum(x["hops"] for x in r)),
                       exact=float(np.mean([x["exact"] for x in r])))
    return f(rows), [dict(strategy=s, **f([x for x in rows if x["strategy"] == s])) for s in dict.fromkeys(x["strategy"] for x in rows)]


def link_alerts(st, e_all, flagged, off, max_gap=DAY):
    """Conventional pipeline: threshold single events first, then join alerts that share a host or credential in time order."""
    last_h, last_u = {}, {}
    parent = np.full(len(flagged), -1, np.int64)
    for i in np.flatnonzero(flagged):
        k = off + i; s, d, u, t = int(st.src[k]), int(st.dst[k]), int(st.cred[k]), st.t[k]
        c = [x for x in (last_h.get(s), last_u.get(u)) if x is not None and t - st.t[off + x] <= max_gap]
        parent[i] = max(c) if c else -1
        last_h[s] = last_h[d] = last_u[u] = i
    return parent


def save_bundle(folder, info, model, st, span, z, machine, hosts, creds, p=None, pooled=False, seed=0):
    """Everything the live console needs to replay `span` with real inference: events, memory snapshot, calibration reference."""
    os.makedirs(folder, exist_ok=True)
    i0, i1 = np.searchsorted(st.t, span)
    so, cu = running_counts(st); gu, gs = groups(st, so, cu, machine)
    lo = np.searchsorted(st.t, max(span[0] - 3 * DAY, FIT)); cal = {}
    for v in range(z.shape[1]):
        g = (gu if v == 0 else gs)[lo:i0]
        for k in ["all"] + ([] if pooled else np.unique(g).tolist()):
            r = np.sort(z[lo:i0, v] if k == "all" else z[lo:i0, v][g == k])
            if len(r) < 2000:
                continue
            n = len(r); keep = np.unique(np.r_[np.linspace(0, n - 1, 800).astype(int), np.arange(max(0, n - max(2000, n // 200)), n)])
            q = r[keep]; cal[f"cal_q_{v}_{k}"] = q; cal[f"cal_c_{v}_{k}"] = np.r_[n, n - np.searchsorted(r, q[1:], side="left")]
    if p is not None:                                             # counts of earlier odd behaviour, so the repeat discount starts warm
        a = int(np.searchsorted(st.t, VAL)); _, sts = discount_all(p[a:i0], st.t[a:i0], st.src[a:i0], st.cred[a:i0], st.n_host, st.n_cred, info["repeat"], info["prior"] or np.inf)
        for v, q in enumerate(sts):
            cal[f"rep_c_{v}"], cal[f"rep_t_{v}"] = q.C.astype(np.float32), q.T
    p0 = np.searchsorted(st.t, span[0] - DAY)
    tri, cnt = np.unique(np.stack([st.cred[p0:i0], st.src[p0:i0], st.dst[p0:i0]], 1).astype(np.int64), axis=0, return_counts=True)
    k = slice(i0, i1)
    np.savez_compressed(f"{folder}/events.npz", t=st.t[k].astype(np.int64), src=st.src[k].astype(np.int64), dst=st.dst[k].astype(np.int64), cred=st.cred[k].astype(np.int64),
                        cat=st.cats[k, 0], y=(st.y[k] > 0).astype(np.int8), prev=np.c_[tri, cnt], **cal)
    json.dump(dict(hosts=hosts, creds=creds, manner=st.meta["manner"]), open(f"{folder}/names.json", "w", encoding="utf8"))
    json.dump({**info, "events": int(i1 - i0), "t0": int(span[0]), "t1": int(span[1]), "events_per_day": int(i0 - p0)}, open(f"{folder}/info.json", "w", encoding="utf8"), indent=1)


def score_with_snapshots(model, st, hi, at, batch=2048, log=print):
    """Plain frozen scoring that also saves the model's memory at the given event indices."""
    model.eval(); model.reset_state(); out, snaps, at = [], {}, sorted(at)
    with torch.no_grad():
        lo = 0
        for stop in [*at, hi]:
            for i, j in st.batches(lo, stop, batch):
                out.append(model.surprise(*model(i, j)).float().cpu()); model.observe(i, j)
            if stop in at:
                snaps[stop] = model.snapshot()
            lo = stop
    return torch.cat(out).numpy(), snaps
