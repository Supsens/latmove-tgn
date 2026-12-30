"""Independent probability, rank, history and same-second tests."""

import itertools
import math
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from forecast import History, Panel, Training, choose, marks, pairs
from measures import rank_metrics
from report import counts, cut
from run import split_day


def frame(rows):
    columns = ["tick", "src", "dst", "auth", "logon", "fail"]
    return pl.DataFrame(
        rows,
        schema={k: pl.UInt32 if i < 3 else pl.UInt8 for i, k in enumerate(columns)},
        orient="row",
    ).with_row_index("id")


def slow(f, check_ids):
    """Direct event append with a time barrier and one endpoint view for a self loop."""
    memory = defaultdict(list)
    ranks = {}
    limit = max(check_ids)
    for _, g in itertools.groupby(f.iter_rows(), lambda r: r[1]):
        cohort = list(g)
        additions = defaultdict(list)
        for ix, _t, s, d, a, b, c in cohort:
            if ix in check_ids:
                ranks[ix] = [[z[-1] for z in memory[h][-4:]] for h in [s, d]]
            additions[s].append((a, b, c, s == d, int(s != d), ix))
            if s != d:
                additions[d].append((a, b, c, False, -1, ix))
        for h, batch in additions.items():
            memory[h] = [*memory[h], *sorted(batch)][-4:]
        if cohort[-1][0] >= limit:
            break
    return ranks


def check_history(f, history, ids):
    expected = slow(f, set(ids))
    observed = {}
    for t in f["tick"].gather_every(max(len(f) // 5, 1)):
        # Repeated cut points are harmless. Never split a second.
        chunk = f.filter((pl.col("tick") > history.state.last) & (pl.col("tick") <= t))
        if not len(chunk):
            continue
        enc = history.update(chunk)
        for j, ix in enumerate(chunk["id"]):
            if ix in expected:
                observed[ix] = [enc.event[v[v >= 0]].tolist() for v in enc.index[j]]
    chunk = f.filter(pl.col("tick") > history.state.last)
    if len(chunk):
        enc = history.update(chunk)
        for j, ix in enumerate(chunk["id"]):
            if ix in expected:
                observed[ix] = [enc.event[v[v >= 0]].tolist() for v in enc.index[j]]
    if expected != observed:
        raise ValueError("Independent history mismatch")


class TestForecast(unittest.TestCase):
    def setUp(self):
        self.info = dict(auth=["a", "b"], logon=["n", "w"])
        self.f = frame(
            [
                (0, 1, 1, 1, 1, 0),
                (1, 1, 2, 1, 2, 1),
                (2, 2, 1, 1, 1, 0),
                (2, 2, 3, 2, 1, 0),
                (2, 2, 1, 1, 1, 1),
                (2, 2, 2, 1, 1, 0),
                (2, 3, 2, 2, 1, 1),
                (2, 1, 2, 1, 1, 0),
                (3, 1, 2, 0, 2, 1),
                (4, 2, 4, 1, 2, 1),
            ]
        )
        self.history = History(self.info)

    def test_memory(self):
        check_history(self.f, self.history, range(len(self.f)))

    def test_static_marginal(self):
        q = self.f[:8]
        h = self.history
        x = Training(6, h.width)
        x.observe(q, h.update(q))
        panel = Panel(x.finish(), [])
        dst = np.array([1, 2, 3, 40])
        for s in (1, 2, 4):
            obs = panel.static(np.full(4, s), dst)
            d = [(a, b) for _, _, a, b, *_ in q.iter_rows() if a != b]
            marginal = Counter(b for _, b in d)
            expected = [
                (d.count((s, k)) + (marginal[k] + 1) / (len(d) + len(marginal) + 1))
                / (1 + sum(a == s for a, _ in d))
                for k in dst
            ]
            np.testing.assert_allclose(obs, expected)
            self.assertAlmostEqual(sum(obs), 1)
        known = np.flatnonzero(panel.target >= 0)
        self.assertAlmostEqual(sum(panel.raw[known]) + panel.mass, 1)
        p = np.repeat(
            np.array([[[known[0], known[0], known[1], 0], [-1, -1, 0, 0]]]), len(known) + 1, axis=0
        )
        probs = panel.recent(np.r_[known, 0], p)
        self.assertAlmostEqual(probs.sum(), 1)
        self.assertAlmostEqual(probs[0], (2 + panel.conditional[known[0]]) / 4 * (1 - panel.mass))
        self.assertAlmostEqual(probs[-1], panel.mass)
        np.testing.assert_allclose(
            panel.recent(known, np.full((len(known), 2, 4), -1)), panel.raw[known]
        )

    def test_categories_and_current(self):
        enc = self.history.update(self.f)
        np.testing.assert_array_equal(self.history.decode(enc.current), marks(self.f))
        q = 8
        other = self.f.with_columns(
            pl.when(pl.col("id") == q).then(2).otherwise(pl.col("auth")).alias("auth")
        )
        changed = History(self.info).update(other)
        _, x, m = enc.gather([q])
        _, y, n = changed.gather([q])
        np.testing.assert_array_equal(x, y)
        np.testing.assert_array_equal(m, n)
        self.assertFalse(np.array_equal(enc.current[q], changed.current[q]))

    def test_pair_keys_and_sampling(self):
        self.assertEqual(
            len(set(pairs(np.array([0, 0, 1, 65535]), np.array([0, 65535, 0, 65535])))), 4
        )
        self.assertEqual(choose(10).tolist(), list(range(10)))
        ids = choose(300000)
        self.assertEqual(len(ids), 262144)
        self.assertTrue(np.all(ids[1:] > ids[:-1]))
        np.testing.assert_array_equal(ids, choose(300000))

    def test_chunks(self):
        f = self.f

        class Source:
            def chunks(self, _):
                yield f[:2]
                yield f[2:]

        self.assertEqual(
            pl.concat(list(split_day(Source(), 0, 1, 3)))["id"].to_list(), list(range(1, 8))
        )

    def test_ties(self):
        v = np.array([9, 5, 5, 5, 3, 2, 1], dtype=np.float32)
        self.assertEqual(cut(v, 2), dict(score=5.0, above=1, equal=3, inclusive=False, alerts=1))
        rule = cut(v, 4)
        self.assertEqual(rule, dict(score=5.0, above=1, equal=3, inclusive=True, alerts=4))
        data = counts(v, [12, 9, 7, 5, 1], np.arange(len(v)) % 4, rule)
        self.assertEqual(data["above"], [0, 0, 1, 1, 6])
        self.assertEqual(data["equal"], [0, 1, 0, 3, 1])
        self.assertEqual(data["alerts"], [1] * 4)

    def test_rank_by_enumeration(self):
        for y in itertools.product((0, 1), repeat=6):
            p = sum(y)
            if p == 0 or p == len(y):
                continue
            z = (3, 3, 3, 2, 1, 1)
            b = [(0, 3, sum(y[:3])), (3, 1, y[3]), (4, 2, sum(y[4:]))]
            order = rank_metrics(6, [r for r in b if r[-1]], range(1, 7))
            ap = (
                sum(
                    sum(label for label, k in zip(y, z, strict=True) if k >= s)
                    / sum(k >= s for k in z)
                    for label, s in zip(y, z, strict=True)
                    if label
                )
                / p
            )
            auc = sum(
                (a > b) + 0.5 * (a == b)
                for a, q in zip(z, y, strict=True)
                for b, r in zip(z, y, strict=True)
                if q > r
            ) / (p * (6 - p))
            self.assertTrue(math.isclose(order["ap"], ap))
            self.assertTrue(math.isclose(order["auroc"], auc))
            paths = [
                (*first, y[3], *last)
                for first in itertools.permutations(y[:3])
                for last in itertools.permutations(y[4:])
            ]
            for i in range(1, 7):
                hits = [sum(x[:i]) for x in paths]
                self.assertEqual([min(hits), max(hits)], order["at"][str(i)])
            head = [x.index(1) + 1 for x in paths]
            self.assertEqual([min(head), max(head)], order["firstRank"])


if __name__ == "__main__":
    unittest.main()
