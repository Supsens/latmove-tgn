import tempfile
import unittest
from pathlib import Path

import numpy as np

from research.atlas_lanl import audit, verify


class LanlTests(unittest.TestCase):
    def test_tied_cutoff_leaves_capacity(self):
        val = np.zeros(2000)
        val[:4] = (1.0, 0.5, 0.5, 0.5)
        rule = dict(threshold=0.5, threshold_semantics="strict")
        _, op, flags = audit.decision(val, np.array([1.0, 0.5, 0.4]), rule)
        self.assertEqual(op, ">")
        self.assertEqual(flags.tolist(), [True, False, False])
        rule["threshold_semantics"] = "inclusive"
        with self.assertRaisesRegex(ValueError, "order statistic"):
            audit.decision(val, np.array([1.0]), rule)

    def test_false_positive_denominator_and_f1(self):
        row = audit.performance(13, 566, 50, 250000)
        self.assertAlmostEqual(row["fpr"], 566 / 250000)
        self.assertAlmostEqual(row["f1"], 26 / 629)
        self.assertEqual(audit.performance(0, 0, 50, 250000)["f1"], 0)

    def test_grouped_average_precision(self):
        y = np.array([1, 0, 1, 0])
        self.assertEqual(audit.ranking_ap(y, np.ones(4)), 0.5)
        self.assertEqual(audit.ranking_ap(y, np.array([1.0, 0.5, 0.5, 0.5])), 0.75)

    def test_compact_records(self):
        self.assertEqual(verify.verify(), (7, 5, 25))

    @unittest.skipUnless(
        (audit.ROOT / audit.PINS["scores"][0]).exists(),
        "Original held-out LANL scores are required",
    )
    def test_recompute_all(self):
        with tempfile.TemporaryDirectory(dir=audit.HERE) as temp:
            folder = Path(temp)
            result = audit.build(out=folder)
            self.assertEqual(verify.verify(folder), (7, 5, 25))
            self.assertEqual(
                (folder / "receipt.json").read_bytes(), (audit.HERE / "receipt.json").read_bytes()
            )
            self.assertEqual([r["events"] for r in result["coverage"]], [170, 756, 1477])
            self.assertEqual(
                [r["delay"] for r in result["models"]], [None, 30, 30, None, 0, 64, 30]
            )
            self.assertEqual(result["cases"][0]["flows"][0]["bytes"], 14996)
