import numpy as np
import pytest
import torch
from trail.stream import Stream, PairTable, FlowTable
from trail.tgn import Trail
from trail.train import fit, score

DEV = "cuda" if torch.cuda.is_available() else "cpu"


def toy(n=6000, seed=0, flows=True):
    """Hosts have habits: each source mostly talks to 3 fixed destinations with its own credential."""
    g = np.random.default_rng(seed)
    H, U = 80, 40
    fav = g.integers(0, H, (H, 3)); own = g.integers(0, U, H)
    s = g.integers(0, H, n); d = fav[s, g.integers(0, 3, n)]
    r = g.random(n) < 0.03
    d[r] = g.integers(0, H, r.sum())
    u = own[s]; t = np.sort(g.integers(0, 40000, n))
    f = dict(hour=np.repeat(np.arange(11), 20), src=g.integers(0, H, 220), dst=g.integers(0, H, 220), flows=g.integers(1, 9, 220).astype(float),
             bytes=g.integers(1, 9999, 220).astype(float), tcp=np.ones(220)) if flows else None
    return Stream(t, s, d, u, np.stack([s % 4, d % 3], 1), H, U, (4, 3), flows=f)


def test_pair_table_matches_dictionary():
    st = toy(2000); tab = PairTable(st.src, st.dst, st.n_host, "cpu"); seen = {}
    T, S, D = (torch.from_numpy(np.asarray(x)).to(ty) for x, ty in ((st.t, torch.float32), (st.src, torch.long), (st.dst, torch.long)))
    for i, j in st.batches(0, 2000, 128):
        f = tab.features(S[i:j], D[i:j], T[i:j])
        for k in range(i, j):
            c, last = seen.get((st.src[k], st.dst[k]), (0, 0))
            assert float(f[k - i, 0]) == (c > 0)
            assert float(f[k - i, 1]) == pytest.approx(np.log1p(c) / 5, abs=1e-5)
            if c:
                assert float(f[k - i, 2]) == pytest.approx(np.log1p(st.t[k] - last) / 10, abs=1e-4)
        for k in range(i, j):
            c, _ = seen.get((st.src[k], st.dst[k]), (0, 0)); seen[st.src[k], st.dst[k]] = (c + 1, st.t[k])
        tab.update(S[i:j], D[i:j], T[i:j])


def test_flow_context_is_strictly_past():
    f = dict(hour=np.array([0, 1]), src=np.array([0, 0]), dst=np.array([1, 1]), flows=np.array([5., 50.]), bytes=np.array([10., 99.]), tcp=np.array([1., 0.]))
    tab = FlowTable(f, 4, "cpu"); a, b = torch.tensor([0]), torch.tensor([1])
    tab.advance(3599); assert tab.features(a, b, torch.tensor([3599.]))[0, 0] == 0
    tab.advance(3600); assert tab.features(a, b, torch.tensor([3600.]))[0, 1] == pytest.approx(np.log1p(5) / 8)
    tab.advance(7199); assert tab.features(a, b, torch.tensor([7199.]))[0, 3] > 0.5   # hour 1 still hidden


def test_future_cannot_change_past_scores():
    a, b = toy(), toy()
    cut = 3000
    while a.t[cut] == a.t[cut - 1]:
        cut += 1
    g = np.random.default_rng(5)
    b.src[cut:], b.dst[cut:], b.cred[cut:] = g.integers(0, 80, 6000 - cut), g.integers(0, 80, 6000 - cut), g.integers(0, 40, 6000 - cut)
    torch.manual_seed(0)
    m = Trail(80, 40, (4, 3), use_flows=True)
    w = {k: v.clone() for k, v in m.state_dict().items()}
    sa = score(m.to(DEV).attach(a, DEV), a, batch=256, log=lambda *x: None)
    m.load_state_dict(w)
    sb = score(m.attach(b, DEV), b, batch=256, log=lambda *x: None)
    ends = [j for _, j in a.batches(0, 6000, 256) if j <= cut]
    assert np.allclose(sa[:ends[-1]], sb[:ends[-1]], atol=1e-4)
    assert not np.allclose(sa[cut + 300:], sb[cut + 300:], atol=1e-2)


def test_learns_habits_and_flags_breaks():
    st = toy(20000, 1, flows=False); torch.manual_seed(0)
    m = Trail(80, 40, (4, 3)).to(DEV).attach(st, DEV)
    h = fit(m, st, 12000, 15000, epochs=3, batch=512, log=lambda *x: None)
    assert h[-1]["val"] < h[0]["train"]
    s = score(m, st, batch=512, log=lambda *x: None)
    pairs, c = {}, np.zeros(20000)
    for k in range(20000):
        c[k] = pairs.get((st.src[k], st.dst[k]), 0); pairs[st.src[k], st.dst[k]] = c[k] + 1
    late = np.arange(20000) >= 15000
    assert np.median(s[late & (c == 0), 1]) > np.percentile(s[late & (c > 20), 1], 95)


@pytest.mark.parametrize("DEV", ["cpu"] + (["cuda"] if torch.cuda.is_available() else []))
def test_snapshot_resumes_exactly(DEV):
    a = toy(6000, 2, flows=False); torch.manual_seed(0)
    m = Trail(80, 40, (4, 3)).to(DEV).attach(a, DEV)
    full, cuts, state = [], list(a.batches(0, 6000, 256)), None
    with torch.no_grad():
        for k, (i, j) in enumerate(cuts):
            if k == 12:
                state, at = m.snapshot(), i
            full.append(m.surprise(*m(i, j)).cpu()); m.observe(i, j)
    full = torch.cat(full)
    b = Stream(a.t[at:], a.src[at:], a.dst[at:], a.cred[at:], a.cats[at:], 80, 40, (4, 3))
    m.attach(b, DEV).restore(state); part = []
    with torch.no_grad():
        for i, j in cuts[12:]:
            part.append(m.surprise(*m(i - at, j - at)).cpu()); m.observe(i - at, j - at)
    assert torch.allclose(torch.cat(part), full[at:], atol=1e-4)
