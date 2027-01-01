"""The false-alarm bound must hold for any graph shape when p-values are valid."""
import numpy as np
import pytest
from trail.evidence import EvidenceFlow, evidence_flow, p_to_e, trace


def test_calibrator_is_an_e_value():
    # integral over (0,1] must be 1: use log-spaced quadrature to resolve the spike at 0
    edges = np.concatenate([np.logspace(-12, -3, 200001), np.linspace(1e-3, 1, 200001)[1:]])
    mid = (edges[1:] + edges[:-1]) / 2
    total = float(np.sum(p_to_e(mid) * np.diff(edges)))
    assert 0.95 < total <= 1.0 + 1e-3          # the missing mass is the tail below 1e-12
    assert np.all(np.diff(p_to_e(np.logspace(-11, 0, 500))) <= 1e-9)


@pytest.mark.parametrize("shape", ["random", "star", "chain", "two_hosts"])
@pytest.mark.parametrize("stake", [0.5, 1.0])
def test_expected_alarms_below_budget(shape, stake):
    n, budget, runs = 20000, 20, 60
    B, counts = n / budget, []
    for r in range(runs):
        g = np.random.default_rng(1000 + r)
        if shape == "random":
            s, d, u, H = g.integers(0, 300, n), g.integers(0, 300, n), g.integers(0, 100, n), 300
        elif shape == "star":
            s, d, u, H = np.zeros(n, int), g.integers(1, 300, n), np.zeros(n, int), 300
        elif shape == "chain":
            s, d, u, H = np.arange(n) % 300, (np.arange(n) + 1) % 300, np.zeros(n, int), 300
        else:
            s, d, u, H = np.arange(n) % 2, (np.arange(n) + 1) % 2, np.zeros(n, int), 2
        e = p_to_e(g.random(n))
        _, alarm, _ = evidence_flow(np.arange(n), s, d, u, e, H, 100, B, stake=stake, half_life=1e12)
        counts.append(alarm.sum())
    mean, se = np.mean(counts), np.std(counts) / np.sqrt(runs)
    assert mean - 2 * se <= budget, (shape, mean)


def _source_view_runs(correct, n=20000, B=200, runs=40):
    # rare sources always look odd GIVEN the credential, although the source view is valid given the credential alone
    out = []
    for r in range(runs):
        g = np.random.default_rng(50 + r)
        prob = np.ones(200); prob[:20] = 0.02; prob /= prob.sum()
        s, d, u = g.choice(200, n, p=prob), g.integers(0, 20, n), g.integers(0, 50, n)   # rare sources are popular destinations
        order = np.argsort(prob, kind="stable"); cum = np.cumsum(prob[order]); rank = np.empty(200); rank[order] = cum
        lo = rank[s] - prob[s]
        p_src = lo + g.random(n) * prob[s]                # exact randomised p-value of "source given credential"
        e_cond = p_to_e(g.random(n)); e_all = (p_to_e(p_src) + e_cond) / 2
        _, alarm, _ = evidence_flow(np.arange(n), s, d, u, e_all, 200, 50, B, e_cond=e_cond if correct else e_all, half_life=1e12, share=(1/3, 1/3, 1/3))
        out.append(alarm.sum())
    return np.mean(out), np.std(out) / np.sqrt(runs)


def test_source_view_must_not_multiply_source_wealth():
    good, se = _source_view_runs(True)
    bad, _ = _source_view_runs(False)
    assert good - 2 * se <= 20000 / 200
    assert bad > 1.5 * good                               # the naive formula over-counts


def test_chain_is_linked_and_traced():
    t = np.array([0, 60, 120, 180]); s = np.array([0, 5, 1, 2]); d = np.array([1, 6, 2, 3]); u = np.array([0, 1, 0, 0])
    e = np.array([200.0, 0.6, 200.0, 200.0])
    A, alarm, parent = evidence_flow(t, s, d, u, e, 10, 2, 1e4)
    assert alarm.tolist() == [False, False, True, False] or alarm[3] or alarm[2]
    hit = int(np.flatnonzero(alarm)[0])
    assert trace(hit, parent)[0] == 0 and 1 not in trace(hit, parent)
    assert A[1] < 1


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        evidence_flow([2, 1], [0, 0], [1, 1], None, [1, 1], 2, 0, 10)
    with pytest.raises(ValueError):
        evidence_flow([1, 2], [0, 0], [1, 1], None, [1, 1], 2, 0, 10, share=(0.9, 0.9, 0))


def test_pieces_equal_one_pass():
    g = np.random.default_rng(3); n = 5000
    t, s, d, u = np.sort(g.integers(0, 9999, n)), g.integers(0, 40, n), g.integers(0, 40, n), g.integers(0, 15, n)
    e, c = p_to_e(g.random(n) ** 1.3), p_to_e(g.random(n) ** 1.3)
    whole = evidence_flow(t, s, d, u, e, 40, 15, 500, e_cond=c)
    f, got = EvidenceFlow(40, 15, 500), []
    for i in range(0, n, 377):
        k = slice(i, i + 377); got.append(f.push(t[k], s[k], d[k], u[k], e[k], c[k]))
    for a, b in zip(whole, [np.concatenate(x) for x in zip(*got)]):
        assert np.array_equal(a, b)
    assert whole[1].sum() > 0


def test_repeat_discount_is_conservative_and_stops_a_noisy_machine():
    from trail.calibrate import RepeatDiscount
    g = np.random.default_rng(3); n = 20000
    t = np.sort(g.integers(0, 86400, n)).astype(float); s = g.integers(0, 50, n); p = g.random(n); noisy = s == 0
    p[noisy] = 1e-3 * g.random(noisy.sum())                         # one harmless machine that is always odd
    q = RepeatDiscount(50, 86400.).push(t, s, p)
    assert np.all(q >= p) and np.all(q <= 1)
    a = RepeatDiscount(50, 86400.); assert np.allclose(np.r_[a.push(t[:7000], s[:7000], p[:7000]), a.push(t[7000:], s[7000:], p[7000:])], q)
    d, u, B = g.integers(0, 50, n), g.integers(0, 30, n), n / 20
    before = evidence_flow(t, s, d, u, p_to_e(p), 50, 30, B)[1].sum(); after = evidence_flow(t, s, d, u, p_to_e(q), 50, 30, B)[1].sum()
    assert after < before / 5                                       # much quieter, but not a guarantee for a badly calibrated machine


def test_first_odd_events_keep_their_strength():
    from trail.calibrate import RepeatDiscount
    q = RepeatDiscount(3, 86400.).push(np.arange(4.), np.zeros(4, int), np.full(4, 1e-4))
    assert q[0] == 1e-4 and np.allclose(q / 1e-4, [1, 2, 3, 4], rtol=1e-3)


def test_own_history_brings_a_busy_noisy_machine_back_to_budget():
    from trail.calibrate import RepeatDiscount
    g = np.random.default_rng(4); n = 200_000
    t = np.sort(g.integers(0, 86400 * 4, n)).astype(float); s = np.where(g.random(n) < .5, 0, g.integers(1, 200, n)); p = g.random(n); p[s == 0] *= 1e-2
    d, u, B = g.integers(0, 200, n), g.integers(0, 100, n), n / 20
    run = lambda q: evidence_flow(t, s, d, u, p_to_e(q), 200, 100, B)[1].sum()
    assert run(p) > 1000 and run(RepeatDiscount(200, 3 * 86400., prior=1e4).push(t, s, p)) <= 40
