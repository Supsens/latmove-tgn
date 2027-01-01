"""Metrics. Every function takes scores where larger = more suspicious."""
import numpy as np


def average_precision(score, pos, weight=None):
    """Tie-safe AP. pos/weight may be counts, so one row can stand for several raw events.

    pos = number of positive raw events in the row, weight = all raw events in the row.
    """
    score, pos = np.asarray(score, np.float64), np.asarray(pos, np.float64)
    weight = np.ones(len(score)) if weight is None else np.asarray(weight, np.float64)
    o = np.argsort(-score, kind="stable")
    s, tp, al = score[o], np.cumsum(pos[o]), np.cumsum(weight[o])
    end = np.r_[np.flatnonzero(np.diff(s)), len(s) - 1]
    tp, al = tp[end], al[end]
    if tp[-1] == 0:
        return float("nan")
    return float(np.sum(np.diff(np.r_[0, tp]) * tp / al) / tp[-1])


def roc_auc(score, pos, weight=None):
    score, pos = np.asarray(score, np.float64), np.asarray(pos, np.float64)
    weight = np.ones(len(score)) if weight is None else np.asarray(weight, np.float64)
    o = np.argsort(score, kind="stable")
    s, p, n = score[o], pos[o], (weight - pos)[o]
    end = np.r_[np.flatnonzero(np.diff(s)), len(s) - 1]
    cp, cn = np.r_[0, np.cumsum(p)[end]], np.r_[0, np.cumsum(n)[end]]
    if cp[-1] == 0 or cn[-1] == 0:
        return float("nan")
    return float(np.sum(np.diff(cp) * (cn[:-1] + cn[1:]) / 2) / (cp[-1] * cn[-1]))


def at_daily_budget(score, t, pos, per_day, day0=None):
    """Spend at most `per_day` alerts in each day on the top-scoring rows of that day."""
    day = np.asarray(t) // 86400
    flag = np.zeros(len(day), bool)
    for d in np.unique(day):
        i = np.flatnonzero(day == d)
        flag[i[np.argsort(-score[i], kind="stable")[:per_day]]] = True
    return prf(flag, pos) | {"alerts": int(flag.sum())}


def prf(flag, pos):
    pos = np.asarray(pos) > 0
    tp, fp, fn, tn = int((flag & pos).sum()), int((flag & ~pos).sum()), int((~flag & pos).sum()), int((~flag & ~pos).sum())
    return dict(tp=tp, fp=fp, fn=fn, precision=tp / max(tp + fp, 1), recall=tp / max(tp + fn, 1),
                f1=2 * tp / max(2 * tp + fp + fn, 1), fpr=fp / max(fp + tn, 1))


def best_f1(score, pos):
    score, pos = np.asarray(score, np.float64), np.asarray(pos) > 0
    o = np.argsort(-score, kind="stable")
    s, tp = score[o], np.cumsum(pos[o])
    end = np.r_[np.flatnonzero(np.diff(s)), len(s) - 1]
    f = 2 * tp[end] / (end + 1 + pos.sum())
    k = int(np.argmax(f))
    return float(f[k]), float(s[end[k]])
