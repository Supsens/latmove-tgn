"""Checks of exact tied-score AP under time-block weights and the external export."""

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = ROOT / "results_final_delivery"


class ExternalTimeSensitivity(unittest.TestCase):
    def test_weighted_rank_matches_explicit_tied_score_replication(self):
        from results_final_delivery.external_time_sensitivity import RankedScores

        scores = np.array([.9, .8, .8, .5, .9, .2])
        labels = np.array([1, 0, 1, 1, 0, 0])
        day_ids = np.array([0, 0, 1, 1, 1, 2])
        ranks = RankedScores(scores, labels, day_ids)
        for multiplicity in ([1, 1, 1], [2, 1, 0], [0, 4, 1]):
            counts = np.asarray(multiplicity)
            w = counts[day_ids]
            expected = average_precision_score(np.repeat(labels, w), np.repeat(scores, w))
            self.assertAlmostEqual(ranks.ap(counts), expected, places=14)
        self.assertIsNone(ranks.ap(np.array([0, 0, 3])))

    def test_external_export_uses_all_events_and_shared_day_blocks(self):
        with tempfile.TemporaryDirectory(dir=DELIVERY, prefix=".time-verification-") as scratch:
            target = Path(scratch) / "reports"
            execution = subprocess.run(
                [sys.executable, "-B", "-m", "results_final_delivery.external_time_sensitivity",
                 "--out", str(target)], cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(execution.returncode, 0, execution.stdout + execution.stderr)
            with (target / "daily_average_precision.csv").open(newline="", encoding="utf-8") as stream:
                days = list(csv.DictReader(stream))
            self.assertEqual([int(day["study_day"]) for day in days], list(range(16, 31)))
            self.assertEqual(sum(int(day["events"]) for day in days), 90000)
            self.assertEqual(sum(int(day["positives"]) for day in days), 42300)
            with (target / "paired_ap_sensitivity.csv").open(newline="", encoding="utf-8") as stream:
                contrasts = list(csv.DictReader(stream))
            self.assertEqual([(r["left"], r["right"]) for r in contrasts], [
                ("tgn", "xgboost_supervised"), ("fixed_xgb_tgn", "xgboost_supervised"),
                ("static_graphsage", "tgn"),
            ])
            self.assertTrue(all(r["valid_draws"] == "500" for r in contrasts))
            self.assertTrue(all("confidence" not in column for column in contrasts[0]))


if __name__ == "__main__":
    unittest.main()
