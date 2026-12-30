"""Check finite-population expectations by independent enumeration and distributions."""

import itertools
import math
import random
import unittest
from statistics import mean

if __package__:
    from .verify import aggregate, expectation
else:
    from verify import aggregate, expectation


class ExpectedAP(unittest.TestCase):
    def test_rank_probabilities(self):
        for n in range(1, 18):
            for m in range(1, n + 1):
                for u in range(n + 1):
                    for h in (1, 4):
                        observed = expectation(n, u, m, h)
                        for ix, ratio in enumerate((1, n / m)):
                            num = sum(
                                math.comb(u, k) * math.comb(n - u, m - k) * h / (h + k * ratio)
                                for k in range(m + 1)
                            )
                            self.assertAlmostEqual(num / math.comb(n, m), observed[ix], 12)

    def test_complete_rankings(self):
        g = random.Random(327827)
        for _ in range(25):
            tagged = [g.randrange(5) for _ in range(4)]
            unmatched = [g.randrange(5) for _ in range(10)]
            m = g.randint(1, 10)
            expected = aggregate(
                [(sum(y >= s for y in tagged), sum(y >= s for y in unmatched)) for s in tagged],
                len(unmatched),
                m,
            )
            for ix, ratio in enumerate((1, len(unmatched) / m)):
                qs = []
                for items in itertools.combinations(unmatched, m):
                    rank = sorted(
                        [(s, 1, 1) for s in tagged] + [(s, 0, ratio) for s in items], reverse=True
                    )
                    tp = cost = ap = 0
                    for _, same_score in itertools.groupby(rank, key=lambda x: x[0]):
                        group = list(same_score)
                        t = sum(r[1] for r in group)
                        tp += t
                        cost += sum(r[2] for r in group)
                        ap += t * tp / cost
                    qs.append(ap / len(tagged))
                self.assertAlmostEqual(mean(qs), expected[ix], 12)

    def test_large_and_tied(self):
        n = 66599543
        for u in (0, 1, 80, 600000, n // 2, n - 2, n):
            for h in (1, 50):
                for m in (1, 10000, 250000, 25000000, n - 1, n):
                    raw, exp = expectation(n, u, m, h)
                    self.assertTrue(raw + 1e-14 >= exp >= h / (h + u) - 1e-14)

    def test_independent_large_distribution(self):
        try:
            import numpy as np
            from scipy.stats import hypergeom
        except ImportError:
            self.skipTest("Optional second numerical implementation requires SciPy")
        for n, u, m, h in [
            (66599543, 8, 250000, 1),
            (66599543, 9830, 250000, 23),
            (66599543, 1300000, 1000000, 48),
            (66599543, 66500000, 25000000, 50),
        ]:
            dist = hypergeom(n, u, m)
            x = np.arange(int(dist.ppf(1e-13)), int(dist.ppf(1 - 1e-13)) + 1)
            p = dist.pmf(x)
            p /= p.sum()
            for ix, factor in enumerate((1, n / m)):
                reference = float((p * h / (h + factor * x)).sum())
                self.assertAlmostEqual(expectation(n, u, m, h)[ix], reference, 8)


if __name__ == "__main__":
    unittest.main()
