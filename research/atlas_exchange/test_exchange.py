"""Enumerate assignments and review subsets to check both the law and the oracle."""

import itertools
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas_exchange import analyze, verify


class ExchangeTest(unittest.TestCase):
    def test_assignment_law(self):
        size = 3
        for counts in itertools.product(range(size + 1), repeat=4):
            mass = [0] * 5
            for chosen in itertools.product(range(size), repeat=4):
                hits = sum(i < c for i, c in zip(chosen, counts, strict=True))
                mass[hits] += 1
            self.assertEqual(analyze.distribution(counts, size), mass)
            self.assertEqual(verify.exact(counts, size), mass)
            self.assertEqual(sum(mass), size**4)
            self.assertEqual(sum(k * m for k, m in enumerate(mass)), sum(counts) * size**3)

    def test_subset_optima(self):
        rng = random.Random(2802)
        for _ in range(12):
            sizes = [[rng.randint(2, 5) for _ in range(3)] for _ in range(4)]
            cap = rng.randint(3, 29)
            best, miss = 0, 3**4
            for mask in range(2**12):
                references = [divmod(i, 3) for i in range(12) if mask & (1 << i)]
                if sum(sizes[g][r] for g, r in references) > cap:
                    continue
                counts = [sum(i == g for i, _ in references) for g in range(4)]
                best = max(best, len(references))
                miss = min(miss, math.prod(3 - c for c in counts))
            self.assertEqual(verify.sharp(sizes, cap), (best, miss))
            for any_hit, target in [(False, best), (True, miss)]:
                actual, witness = analyze.optimum(sizes, cap, any_hit)
                self.assertEqual(actual, target)
                cost = sum(sum(sorted(group)[:k]) for group, k in zip(sizes, witness, strict=True))
                self.assertLessEqual(cost, cap)

    def test_concentration_and_spread(self):
        maximum = analyze.distribution((20, 0, 0, 0))
        spread = analyze.distribution((5, 5, 5, 5))
        self.assertEqual(maximum, [10 * 30**3, 20 * 30**3, 0, 0, 0])
        self.assertGreater(spread[0], maximum[0])
        self.assertEqual(sum(i * x for i, x in enumerate(spread)), maximum[1])
        r = analyze.bounds("test", 1, [[2] * 30] * 4, 80)
        self.assertEqual(r["best_references"], 40)
        self.assertEqual(r["least_zero_assignments"], 0)

    def test_prefix_cost(self):
        # The next five-position path would exceed 80. Do not skip to a shorter path.
        queue = [tuple(range(i, i + 3)) for i in range(26)] + [(30, 31, 32, 33, 34), (35, 36)]
        for fn in (analyze.prefix, verify.review):
            self.assertEqual(fn(queue, 20), queue[:20])
            self.assertEqual(fn(queue, 80), queue[:26])


if __name__ == "__main__":
    unittest.main()
