import math
import unittest

import numpy as np
import polars as pl
from reduction import ap, changes
from score import WriterIndex


class TestContrasts(unittest.TestCase):
    def test_time_and_separate_queries(self):
        frame = pl.DataFrame(
            {
                "id": [0, 2, 4, 6, 9, 17, 18],
                "tick": [2, 2, 3, 4, 4, 4, 21],
                "src": [0, 1, 0, 3, 0, 0, 0],
                "dst": [1, 0, 0, 0, 1, 3, 2],
                "auth": [3, 1, 2, 3, 1, 2, 0],
                "logon": [2, 2, 2, 2, 1, 0, 0],
                "fail": [1, 0, 0, 0, 0, 0, 1],
            }
        ).cast(pl.UInt32)
        index = WriterIndex(frame)
        targets = pl.DataFrame(
            {
                "id": [1, 3, 11],
                "tick": [2, 4, 7],
                "src": [0, 0, 0],
                "dst": [0, 0, 65535],
                "auth": [1] * 3,
                "logon": [0] * 3,
                "fail": [0] * 3,
            }
        ).cast(pl.UInt32)
        ix, roles, ok = index.positions(targets)
        self.assertFalse(ok[0].any())
        self.assertFalse(ok[2, 1].any())
        self.assertEqual(ix[1, 0, ok[1, 0]].tolist(), [1, 0, 2])
        self.assertEqual(roles[1, 1, ok[1, 1]].tolist(), [-1, 1, 0])
        self.assertEqual(ix[2, 0].tolist(), [2, 4, 5, 3])
        self.assertEqual(roles[2, 0].tolist(), [0, 1, 1, -1])
        cur, msg, mask = index.gather(targets)
        self.assertFalse(msg[~mask].any())
        self.assertFalse(cur[:, -4:].any())
        self.assertAlmostEqual(msg[2, 0, -1, -1], math.log1p(3) / math.log1p(86400))
        np.testing.assert_array_equal(msg[1, 0], msg[1, 1])
        one = index.gather(targets[2:])
        np.testing.assert_array_equal(one[1][0], msg[2])

    def test_ties_and_day_omission(self):
        tags = [dict(day=21), dict(day=22), dict(day=22)]
        scores = [0.8, 0.8, 0.5]
        days = [
            dict(day=21, above=[1, 1, 3], equal=[2, 2, 0]),
            dict(day=22, above=[0, 0, 1], equal=[1, 1, 1]),
        ]
        self.assertAlmostEqual(ap(tags, scores, days), (2 / 4 + 2 / 4 + 3 / 5) / 3)
        self.assertEqual(ap(tags, scores, days, 21), 1)
        self.assertAlmostEqual(ap(tags, scores, days, 22), 1 / 3)

    def test_interaction(self):
        v = [0.8, 0.04, 0.3, 0.02]
        diff = changes(v, "ap")
        self.assertAlmostEqual(diff["interaction"], 0.48)
        self.assertAlmostEqual(diff["queueMean"], -0.52)
        self.assertAlmostEqual(diff["historyMean"], -0.26)
        self.assertAlmostEqual(changes(v, "log10")["total"], math.log10(0.025))
        with self.assertRaises(ValueError):
            changes([0.5, 0.7, 0.8, 0.2], "ap")

    def test_scale(self):
        v = [0.6, 0.3, 0.2, 0.1]
        self.assertAlmostEqual(changes(v, "log10")["interaction"], 0)
        self.assertAlmostEqual(changes(v, "ap")["interaction"], 0.2)


if __name__ == "__main__":
    unittest.main()
