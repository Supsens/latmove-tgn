import unittest

import numpy as np
import polars as pl
from encode import FIELDS, check_histories, get_targets, histories, masks


def graph(rows):
    return pl.DataFrame(
        rows,
        schema={k: pl.UInt32 if i < 4 else pl.UInt8 for i, k in enumerate(FIELDS)},
        orient="row",
    )


class WriterTests(unittest.TestCase):
    def test_query_exclusion_and_tie(self):
        q = graph([(5, 12, 1, 2, 0, 0, 0), (6, 13, 1, 2, 0, 0, 0), (10, 14, 3, 3, 1, 2, 1)])
        w = graph(
            [
                (1, 4, 1, 1, 2, 3, 1),
                (2, 5, 2, 1, 2, 3, 0),
                (3, 5, 1, 2, 2, 3, 0),
                (4, 12, 3, 2, 2, 1, 0),
                (7, 13, 1, 4, 1, 1, 0),
                (8, 13, 1, 3, 1, 1, 1),
            ]
        )
        x = histories(q, w)
        self.assertEqual(3, check_histories(q, w, x, [0, 1, 2]))
        self.assertEqual([1, 2, 3], x.event[x.index[0, 0, :3]].tolist())
        self.assertEqual([0, -1, 1], x.role[0, 0, :3].tolist())
        # At host 2 the earlier destination role sorts ahead of the source.
        self.assertEqual([3, 2], x.event[x.index[0, 1, :2]].tolist())
        self.assertEqual([3, 2, 4], x.event[x.index[1, 1, :3]].tolist())
        np.testing.assert_array_equal(x.index[2, 0], x.index[2, 1])
        self.assertFalse(np.any(x.event[x.index[x.index >= 0]] == 5))
        self.assertEqual(x.gather(np.arange(3))[1].dtype, np.float32)

    def test_random_histories(self):
        g = np.random.default_rng(114)
        n = 2500
        rows = np.column_stack(
            [
                np.arange(n),
                np.sort(g.integers(0, 100, n)),
                g.integers(0, 9, (n, 4)),
                g.integers(0, 2, n),
            ]
        )
        all_events = graph(rows.tolist())
        for _ in range(6):
            w = all_events[np.flatnonzero(g.random(n) < 0.65)]
            q = all_events[np.flatnonzero(g.random(n) < 0.42)]
            enc = histories(q, w)
            self.assertEqual(len(q), check_histories(q, w, enc, np.arange(len(q))))

    def test_tag_blindness(self):
        _, ids, y = get_targets()
        tags = ids[y]
        a, summary = masks(tags, 1)
        b, _ = masks(tags + 1, 1)
        np.testing.assert_array_equal(a["blind"], b["blind"])
        self.assertTrue(np.all(np.isin(tags, a["retained"])))
        self.assertEqual(
            len(np.setdiff1d(a["blind"], a["retained"])),
            sum(x["replaced"] for x in summary.values()),
        )
        self.assertEqual(len(a["blind"]), 450700)


if __name__ == "__main__":
    unittest.main()
