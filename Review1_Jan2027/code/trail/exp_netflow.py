"""Unseen attack families on network flows.

TRAIL is fitted on benign flows only, so every attack family is unseen. A supervised XGBoost is the reference:
"seen" = the tested family was in its training data, "unseen" = that family was removed from it.
Every method gets its alert threshold from the same benign calibration flows (target false-positive rate).
"""
import json, os
import numpy as np
import torch
from . import baselines as bl
from .datasets import netflow
from .evidence import evidence_flow, p_to_e
from .metrics import average_precision, roc_auc
from .stream import Stream
from .tgn import Trail
from .train import fit, score


def subset(st, keep):
    m = {k: (v[keep] if isinstance(v, np.ndarray) and len(v) == len(st) else v) for k, v in st.meta.items()}
    return Stream(st.t[keep], st.src[keep], st.dst[keep], st.cred[keep], st.cats[keep], st.n_host, st.n_cred, st.cat_sizes, y=st.y[keep], meta=m)


CONDITIONS = {
    "raw": "Attack flows keep their original addresses. Attackers never appear in normal traffic, so 'first seen' is enough.",
    "insider": "Each attacker acts through a machine that already has normal traffic (a compromised insider).",
    "known_route": "Attack flows travel between machine pairs that already exchange normal traffic. Only behaviour can reveal them.",
}


def relabel(st, fit_end, condition, seed=2027):
    """Re-route attack flows (addresses only; sizes, services and times are untouched). See CONDITIONS."""
    if condition == "raw":
        return st
    g = np.random.default_rng(seed)
    b = np.flatnonzero(st.y[:fit_end] == 0); mal = np.flatnonzero(st.y == 1)
    src, dst = st.src.copy(), st.dst.copy()
    _, fam = np.unique(st.meta["attack"][mal].astype(str), return_inverse=True)
    H = np.int64(st.n_host)
    if condition == "insider":
        v, c = np.unique(st.src[b], return_counts=True); pool = v[c >= max(50, np.quantile(c, 0.5))]
        _, k = np.unique(st.src[mal] * H + fam, return_inverse=True)
        src[mal] = g.choice(pool, k.max() + 1)[k]
        same = src == dst; src[same] = st.src[same]
    else:
        v, c = np.unique(st.src[b] * H + st.dst[b], return_counts=True)
        pool = v[(c >= max(50, np.quantile(c, 0.5))) & (v // H != v % H)]
        _, k = np.unique((st.src[mal] * H + st.dst[mal]) * 64 + fam, return_inverse=True)
        pick = g.choice(pool, k.max() + 1)[k]
        src[mal], dst[mal] = pick // H, pick % H
    return Stream(st.t, src, dst, st.cred, st.cats, st.n_host, st.n_cred, st.cat_sizes, y=st.y, meta=st.meta)


def fixed_p(score, ref):
    r = np.sort(ref)
    return (1 + len(r) - np.searchsorted(r, score, side="left")) / (1 + len(r))


def family_recall(s, thr, fam, names):
    return {f: float((s[fam == f] >= thr).mean()) for f in names}


def run(name, out, device, seeds=(0, 1, 2), fit_frac=0.6, cal_frac=0.2, first_day_s=None, epochs=5, max_fit=900_000, log=print, online_lr=0.0, condition="known_route", methods=("rarity", "iforest", "sage", "tgn", "trail")):
    os.makedirs(out, exist_ok=True)
    full = netflow(name); full.src, full.dst = full.src.astype(np.int64), full.dst.astype(np.int64)
    first = int(np.searchsorted(full.t, first_day_s))
    full = relabel(full, first, condition)
    y, fam = full.y, full.meta["attack"]
    keep = np.ones(len(full), bool); keep[:first] = y[:first] == 0        # benign-only fitting and calibration period
    st = subset(full, keep)
    nb = int((y[:first] == 0).sum())
    lo = max(0, int(nb * (fit_frac + cal_frac)) - max_fit)                # most recent benign flows if the day is huge
    tr, va, cal = int(nb * fit_frac * 0.9), int(nb * fit_frac), nb
    test = np.arange(nb, len(st)); fy, ff = st.y[test], st.meta["attack"][test]
    fams = [f for f in np.unique(ff) if f != "Benign" and (ff == f).sum() >= 100]
    log(f"{name}: fit {tr:,} val {va-tr:,} calibrate {cal-va:,} test {len(test):,} ({fy.sum():,} attacks) families {len(fams)}")
    res = []

    def report(method, seed, s_all, seen=None):
        s, c = s_all[test], s_all[va:cal]
        row = dict(method=method, seed=seed, ap=average_precision(s, fy), auc=roc_auc(s, fy))
        for a in (0.01, 0.001):
            thr = np.quantile(c, 1 - a, method="higher")
            thr = np.nextafter(thr, np.inf)
            hit = s >= thr
            tp, fp = int((hit & (fy == 1)).sum()), int((hit & (fy == 0)).sum())
            row[f"fpr@{a}"], row[f"recall@{a}"] = fp / max((fy == 0).sum(), 1), tp / max(fy.sum(), 1)
            row[f"f1@{a}"] = 2 * tp / max(tp + fp + fy.sum(), 1)
            row[f"family@{a}"] = family_recall(s, thr, ff, fams)
            row[f"macro@{a}"] = float(np.mean(list(row[f"family@{a}"].values())))
        res.append(row)
        log(f"  {method:28s} seed {seed}: AP {row['ap']:.4f} AUC {row['auc']:.4f} macro-recall@1%FPR {row['macro@0.01']:.3f} real FPR {row['fpr@0.01']:.4f}")
        json.dump(res, open(f"{out}/{name}_{condition}.json", "w"), indent=1)

    feat = np.concatenate([bl.causal_features(st, device), st.meta["num"]], 1)
    if "rarity" in methods:
        report("Pair rarity (EdgeBank-style)", 0, bl.rarity(feat))
    for sd in seeds:
        if "iforest" in methods:
            report("Isolation Forest", sd, bl.isolation_forest(feat, 0, va, sd))
        if "sage" in methods:
            report("Static GraphSAGE", sd, bl.static_graph(st, va, device, seed=sd))
        for label, kw in (("TGN (host memory only)", dict(use_pairs=False)), ("TRAIL encoder", {})):
            if ("trail" if label == "TRAIL encoder" else "tgn") not in methods:
                continue
            torch.manual_seed(sd)
            m = Trail(st.n_host, 0, st.cat_sizes, seed=sd, **kw).to(device).attach(st, device)
            fit(m, st, tr, va, epochs=epochs, seed=sd, log=lambda *a: None)
            z = score(m, st, online_lr=online_lr, online_from=va, seed=sd, log=lambda *a: None)[:, 1:]
            p = np.stack([fixed_p(z[:, v], z[va:cal, v]) for v in range(z.shape[1])], 1)
            e = p_to_e(p).mean(1)
            report(label, sd, np.log(e))
            if label == "TRAIL encoder":
                A, _, _ = evidence_flow(st.t, st.src, st.dst, None, np.where(np.arange(len(st)) < va, 1.0, e), st.n_host, 0, np.inf, share=(.5, .5, 0), half_life=3600., reset=False)
                report("TRAIL (encoder + evidence)", sd, np.log(A))
                np.savez_compressed(f"{out}/{name}_{condition}_s{sd}.npz", e=e.astype(np.float32), A=np.log(A).astype(np.float32), p=p.astype(np.float32))
    return res


def supervised_lofo(name, out, device, first_day_s, log=print, chronological=True, seeds=(0,), condition="known_route"):
    """XGBoost with and without the tested family in its training data."""
    full = netflow(name); full.src, full.dst = full.src.astype(np.int64), full.dst.astype(np.int64)
    full = relabel(full, int(np.searchsorted(full.t, first_day_s)), condition); y, fam = full.y, full.meta["attack"]
    feat = np.concatenate([bl.causal_features(full, device), full.meta["num"]], 1)
    day = ((full.t + (full.meta["ms0"] / 1000) % 86400) // 86400).astype(int)
    fams = [f for f in np.unique(fam) if f != "Benign" and (fam == f).sum() >= 100]
    first = int(np.searchsorted(full.t, first_day_s)); rows = []
    for sd in seeds:
        g = np.random.default_rng(sd)
        for f in fams:
            if chronological:
                trn, tst = np.arange(first), np.arange(first, len(full))
            else:
                days = np.unique(day[fam == f]); is_t = np.isin(day, days)
                trn, tst = np.flatnonzero(~is_t), np.flatnonzero(is_t)
            tst = tst[(fam[tst] == f) | (y[tst] == 0)]
            for seen in (True, False):
                tr = trn if seen else trn[fam[trn] != f]
                if not chronological and seen:                 # family exists only on its own day: lend it half of those flows
                    own = tst[fam[tst] == f]; half = g.permutation(own)[: len(own) // 2]
                    tr = np.sort(np.r_[trn, half]); te = np.setdiff1d(tst, half)
                else:
                    te = tst
                ben = tr[y[tr] == 0]; cal = ben[-max(len(ben) // 10, 1):]
                fitidx = np.setdiff1d(tr, cal, assume_unique=True)
                if len(fitidx) > 2_000_000:
                    a = fitidx[y[fitidx] == 1]; b = fitidx[y[fitidx] == 0]
                    fitidx = np.sort(np.r_[g.choice(a, min(len(a), 600_000), False), g.choice(b, min(len(b), 1_400_000), False)])
                s = bl.xgboost_supervised(feat, full.cats, y, fitidx, sd, device="cuda" if str(device).startswith("cuda") else "cpu")
                thr = np.nextafter(np.quantile(s[cal], .99, method="higher"), np.inf)
                pos = te[y[te] == 1]; neg = te[y[te] == 0]
                rows.append(dict(family=f, seen=seen, seed=sd, recall=float((s[pos] >= thr).mean()), fpr=float((s[neg] >= thr).mean()), ap=average_precision(s[te], y[te]), n=int(len(pos)), n_train_family=int((fam[fitidx] == f).sum())))
                log(f"  XGBoost {f:26s} seen={seen} recall {rows[-1]['recall']:.3f} fpr {rows[-1]['fpr']:.4f} (training examples of family: {rows[-1]['n_train_family']})")
        json.dump(rows, open(f"{out}/{name}_{condition}_xgb.json", "w"), indent=1)
    return rows
