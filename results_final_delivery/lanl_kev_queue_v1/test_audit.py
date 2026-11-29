import importlib
import sys
import unittest
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.rows = pl.DataFrame({"event_id": [11, 12, 13], "timestamp": [1, 1, 2],
                                  "label": [0, 1, 1], "xgboost": [.8, .5, .1],
                                  "base_tgn": [.1, .9, .6]})
        self.kev = self.rows.head(2).select("event_id", "timestamp", "label").with_columns(
            pl.Series("released_score", [.2, .2]), pl.Series("tuned_score", [.2, .8]))

    def test_preserves_roster_order_and_full_features(self):
        from queue_audit import project_queue
        out = project_queue(self.rows, [(11, 1), (13, 2)], [[11, 1], [13, 2]])
        self.assertEqual(out["event_id"].to_list(), [11, 13])
        self.assertEqual(out["base_tgn"].to_list(), [.1, .6])

    def test_different_cloud_roster_rejected(self):
        from queue_audit import project_queue
        with self.assertRaises(ValueError):
            project_queue(self.rows, [(11, 1)], [[12, 1]])

    def test_inclusive_gate_and_ties_in_queue_only(self):
        from queue_audit import compare
        metrics = compare(self.rows, self.kev, "test", .5, [[11, 1], [12, 1]])
        self.assertEqual({r["method"]:r["within_queue_AP"] for r in metrics},
                         {"xgboost": .5, "base_tgn": 1., "kev_released": .5, "kev_tuned": 1.})
        self.assertTrue(all(r["queue_events"] == 2 and r["queue_positives"] == 1 for r in metrics))

    def test_bad_queue_signals_fail_closed(self):
        from queue_audit import compare
        for bad in (self.kev.reverse(), self.kev.head(1), self.kev.with_columns(pl.lit(0).alias("label")),
                    self.kev.with_columns(pl.lit(float("nan")).alias("tuned_score"))):
            with self.subTest(rows=bad.height), self.assertRaises(ValueError):
                compare(self.rows, bad, "test", .5, [[11, 1], [12, 1]])
