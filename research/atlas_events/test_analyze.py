import itertools
import tempfile
import unittest
from pathlib import Path

import analyze
import numpy as np
import polars as pl
import verify


class RankTests(unittest.TestCase):
    def test_tie_bounds_against_every_possible_order(self):
        y = np.array([1, 1, 0, 0, 1, 0])
        s = np.array([0.9, 0.5, 0.5, 0.5, 0.5, 0.1])
        rank = analyze.ranking(s, analyze.tie_keys(range(6)), y)
        self.assertAlmostEqual(rank["ap"], (1 + 2 * 3 / 5) / 3)
        prefix = np.r_[0, np.cumsum(y[rank["order"]])]
        paths = [[1, *perm, 0] for perm in itertools.permutations(y[1:5])]
        for k in range(1, 7):
            observed, lower, upper = analyze.counts(
                prefix, rank["first"][k - 1], rank["last"][k - 1], k
            )
            alternatives = [sum(path[:k]) for path in paths]
            self.assertEqual((lower, upper), (min(alternatives), max(alternatives)))
            self.assertIn(observed, alternatives)

    def test_hash_tie_key_invariant_to_row_order(self):
        ids = np.array([821, 14, 41, 29, 310])
        expected = None
        for order in [np.arange(5), np.array([1, 0, 3, 4, 2])]:
            sample = ids[order]
            rank = analyze.ranking(np.ones(5), analyze.tie_keys(sample), sample % 2)
            actual = sample[rank["order"]].tolist()
            if expected is None:
                expected = actual
            self.assertEqual(actual, expected)

    def test_nonfinite_scores_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid score"):
            analyze.ranking(np.array([0.1, np.nan]), np.arange(2), np.array([0, 1]))

    def test_misalignment_rejected(self):
        test = pl.DataFrame({"event_id": [10, 11], "timestamp": [2, 2], "label": [1, 1]})
        with self.assertRaisesRegex(ValueError, "Prediction identity"):
            analyze.align(test, test, test.reverse(), None)

    def test_lookup_excludes_negative_only_and_unseen_hosts(self):
        train = pl.DataFrame({"source_host": ["x", "x", "y"], "label": [0, 1, 0]})
        test = pl.DataFrame({"source_host": ["x", "y", "z"], "label": [0, 1, 1]})
        sources = analyze.source_lookup(train)
        self.assertEqual(sources, ["x"])
        rows, _ = analyze.source_audit({"test": test}, sources)
        self.assertEqual(rows[0]["reviews"], 1)
        self.assertEqual(rows[0]["hits"], 0)
        self.assertEqual(rows[0]["unseen_tagged_sources"], 2)

    def test_published_ledgers(self):
        self.assertEqual(verify.verify(), 502)

    @unittest.skipUnless(
        (analyze.ROOT / ".build/observed-lanl-shifts").exists(),
        "Requires the local score archive and shift fragments",
    )
    def test_repeat_from_archives(self):
        with tempfile.TemporaryDirectory(dir=analyze.HERE) as temporary:
            out = Path(temporary)
            data = analyze.build(analyze.ROOT, out)
            self.assertEqual(verify.verify(out), 502)
            self.assertEqual(
                (out / "receipt.json").read_bytes(), (analyze.HERE / "receipt.json").read_bytes()
            )
            point = data["points"][245]
            self.assertEqual([point[m]["hits"] for m in analyze.MODELS], [34, 33, 39])
            self.assertEqual([point[m]["covered"] for m in analyze.MODELS], [2, 2, 4])
            self.assertEqual(point["graph_history"]["sharedReviews"], 171)
            self.assertEqual(point["graph_broad"]["sharedReviews"], 44)
            self.assertEqual(data["sourceControl"]["testReviews"], 61)
            self.assertEqual(data["sourceControl"]["fullPrefixReviews"], 892)
            with (out / "budget.csv").open("a") as stream:
                stream.write("altered")
            with self.assertRaisesRegex(ValueError, "Changed budget.csv"):
                verify.verify(out)


if __name__ == "__main__":
    unittest.main()
