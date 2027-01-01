import copy
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
import pytest
from trail import swarm as sw
from trail.evidence import evidence_flow, p_to_e


def quiet(g, hours, per_hour=400, nh=300, nu=500, h0=0):
    """Harmless logins: independent uniform joint p-values, more logins by day than by night."""
    n = [int(per_hour * (2 if 8 <= (h0 + h) % 24 < 18 else 1)) for h in range(hours)]
    t = np.sort(np.concatenate([(h0 + h) * 3600 + g.integers(0, 3600, k) for h, k in enumerate(n)]))
    return t, g.integers(0, nh, len(t)), g.integers(0, nu, len(t)), g.random(len(t))


def test_fisher_is_uniform_for_uniform_input():
    p = sw.fisher(np.random.default_rng(0).random((200000, 3)))
    for a in (.5, .1, .01, .001):
        assert abs((p <= a).mean() - a) < 4 * np.sqrt(a / 200000)


def test_counters_match_a_plain_count():
    g = np.random.default_rng(1); t = np.sort(g.integers(0, 7200, 150)); s, u, p = g.integers(0, 12, 150), g.integers(0, 12, 150), g.random(150) * 1e-2
    cut = (4e-3, 1e-2); x = sw.counters(t, s, u, p, cut)
    for i in range(150):
        w = [j for j in range(i + 1) if t[j] > t[i] - sw.WINDOW]; us, uu, m = set(), set(), 0
        for j in sorted(w, key=lambda j: (p[j], j)):
            if p[j] <= cut[0] and s[j] not in us and u[j] not in uu:
                us.add(s[j]); uu.add(u[j]); m += 1
        assert x[i, 0] == m == len(sw.group(t, s, u, p, cut, i, 0))
        assert x[i, 1] == len({s[j] for j in w if u[j] == u[i]})


def same(a, b):
    assert a.logins == b.logins and a.peaks == b.peaks and len(a.cases) == len(b.cases)
    for c, d in zip(a.cases, b.cases):
        assert c["steps"] == d["steps"] and c["opened"] == d["opened"] and len(c["alarms"]) == len(d["alarms"])


def swarm(g, t0, agents, nh, nu, length=1800, p=1e-7):
    return np.sort(g.integers(0, length, agents)) + t0, g.choice(nh, agents, replace=False), g.choice(nu, agents, replace=False), np.full(agents, p)


def merge(a, b):
    o = np.argsort(np.r_[a[0], b[0]], kind="stable"); return [np.r_[x, y][o] for x, y in zip(a, b)], np.r_[np.zeros(len(a[0]), bool), np.ones(len(b[0]), bool)][o]


def test_pieces_give_the_same_result_as_one_pass():
    g = np.random.default_rng(2); (t, s, u, p), _ = merge(quiet(g, 100), swarm(g, 90 * 3600 + 500, 20, 300, 500))
    one = sw.SwarmWatch(13000, 300, 500); one.push(0, t, s, u, p); two = sw.SwarmWatch(13000, 300, 500); i = 0
    while i < len(t):
        j = min(len(t), i + int(g.integers(1, 900))); two.push(i, t[i:j], s[i:j], u[i:j], p[i:j]); i = j
    assert one.cases; same(one, two)


def test_restart_from_the_hourly_table():
    g = np.random.default_rng(3); (t, s, u, p), _ = merge(quiet(g, 100), swarm(g, 95 * 3600 + 500, 20, 300, 500)); k = int(np.searchsorted(t, 90 * 3600))
    a = sw.SwarmWatch(13000, 300, 500); a.push(0, t, s, u, p)
    w = sw.SwarmWatch(13000, 300, 500); w.push(0, t[:k], s[:k], u[:k], p[:k]); b = sw.SwarmWatch(13000, 300, 500, (w.h0, w.logins, w.peaks)); b.rows = w.rows; b.push(k, t[k:], s[k:], u[k:], p[k:])
    assert len(a.cases) >= 1 and a.cases[-1]["steps"] == b.cases[-1]["steps"]


def test_false_alarm_bound_in_simulation():
    """Exchangeable hours: at most 48 / (n + 1) hours a day with a false alarm (ties make it lower)."""
    hits = days = 0
    for seed in range(6):
        g = np.random.default_rng(seed); w = sw.SwarmWatch(13000, 300, 500); w.push(0, *quiet(g, 24 * 15))
        hits += len({int(a["t"] // 3600) for c in w.cases for a in c["alarms"]}); days += 12
    bound = 48 / (sw.SIMILAR + 1)
    assert hits / days <= bound + 3 * np.sqrt(bound / days)


def test_swarm_is_seen_here_and_not_by_the_path_layer():
    g = np.random.default_rng(5); base = quiet(g, 100); n = 24
    (t, s, u, p), mine = merge(base, swarm(g, 90 * 3600 + 500, n, 300, 500, p=1e-9)); w = sw.SwarmWatch(13000, 300, 500); w.push(0, t, s, u, p)
    c = max(w.cases, key=lambda c: sum(mine[r] for r in c["steps"])); assert any(mine[a["members"]].mean() > .5 for a in c["alarms"]) and sum(mine[r] for r in c["steps"]) >= n * .9
    d = g.integers(0, 300, len(t)); e = np.minimum(p_to_e(p), 60)                     # 60 is the largest e-value a login can have in our setting
    _, alarm, _ = evidence_flow(t.astype(float), s, d, u, e, 300, 500, 13000 / 2, share=(.3, .6, .1), half_life=21600., stake=.5)
    assert not alarm[mine].any()


def test_shared_key_lists_only_that_account():
    g = np.random.default_rng(6); k = 15; key = (np.sort(g.integers(0, 1500, k)) + 90 * 3600, g.choice(300, k, replace=False), np.full(k, 499), np.full(k, 2e-3))
    a, b = quiet(g, 100, nu=499), key; (t, s, u, p), mine = merge(a, b); w = sw.SwarmWatch(13000, 300, 500); w.push(0, t, s, u, p)
    c = w.cases[-1]; assert c["alarms"][0]["kind"] == 1 and all(u[r] == 499 for r in c["steps"]) and len(c["steps"]) == k


def test_known_attacks_stay_out_of_the_record():
    g = np.random.default_rng(8); t, s, u, p = quiet(g, 130); n = len(t); hits = {}
    at = np.concatenate([(h * 3600 + 600 + 20 * np.arange(25)) for h in (120, 122)]); t = np.r_[t, at]; s = np.r_[s, 400 + np.arange(50)]; u = np.r_[u, 600 + np.arange(50)]; p = np.r_[p, np.full(50, 1e-6)]
    o = np.argsort(t, kind="stable"); t, s, u, p, known = t[o], s[o], u[o], p[o], (np.arange(len(t)) >= n)[o]; second = lambda w: [c for c in w.cases if any(a["t"] >= 122 * 3600 for a in c["alarms"])]
    for name, k in (("seen as normal", None), ("known", known)):
        w = sw.SwarmWatch(13000, 500, 700); w.push(0, t, s, u, p, k); hits[name] = w
    assert len(second(hits["seen as normal"])) == 0 and len(second(hits["known"])) == 1                          # the first swarm must not hide the second one
    plain = sw.SwarmWatch(13000, 500, 700); plain.push(0, t[~known], s[~known], u[~known], p[~known]); assert plain.peaks == hits["known"].peaks      # the record is that of normal traffic alone
    b = sw.SwarmWatch(13000, 500, 700)
    for i in range(0, len(t), 97): b.push(i, t[i:i + 97], s[i:i + 97], u[i:i + 97], p[i:i + 97], known[i:i + 97])
    same(hits["known"], b)


def test_no_alarm_without_enough_history():
    g = np.random.default_rng(7); (t, s, u, p), _ = merge(quiet(g, 60), swarm(g, 50 * 3600, 24, 300, 500)); w = sw.SwarmWatch(13000, 300, 500); w.push(0, t, s, u, p); assert not w.cases
    w = sw.SwarmWatch(13000, 300, 500, least=24); w.push(0, t, s, u, p); assert w.cases
