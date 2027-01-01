import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score
from trail.calibrate import rolling_p
from trail.metrics import average_precision, roc_auc, at_daily_budget, best_f1


def test_matches_sklearn_with_ties_and_counts():
    g = np.random.default_rng(0)
    for _ in range(20):
        s, n = np.round(g.normal(size=400), 1), g.integers(1, 5, 400)
        pos = np.minimum(g.binomial(1, .1, 400) * g.integers(1, 5, 400), n); pos[0] = 1
        S = np.repeat(s, n); Y = np.concatenate([np.r_[np.ones(p), np.zeros(k - p)] for p, k in zip(pos, n)])
        assert abs(average_precision(s, pos, n) - average_precision_score(Y, S)) < 1e-9
        assert abs(roc_auc(s, pos, n) - roc_auc_score(Y, S)) < 1e-9


def test_rolling_p_is_uniform_and_causal():
    g = np.random.default_rng(1); n = 60000
    t = np.sort(g.uniform(0, 10 * 86400, n)); x = g.normal(size=n); grp = g.integers(0, 3, n)
    p = rolling_p(x, t, grp, warm=2 * 86400, min_ref=500)
    late = t > 3 * 86400
    for a in (.001, .01, .1, .5):
        assert abs((p[late] <= a).mean() - a) < 4 * np.sqrt(a / late.sum()) + 2e-4
    y = x.copy(); y[t > 6 * 86400] += 50
    q = rolling_p(y, t, grp, warm=2 * 86400, min_ref=500)
    assert np.array_equal(p[t < 6 * 86400], q[t < 6 * 86400])


def test_budget_and_f1():
    t = np.r_[np.zeros(10), np.full(10, 86400)]; s = np.r_[np.arange(10), np.arange(10)]; y = s == 9
    r = at_daily_budget(s, t, y, 1)
    assert r["tp"] == 2 and r["fp"] == 0 and best_f1(s, y)[0] == 1.0
