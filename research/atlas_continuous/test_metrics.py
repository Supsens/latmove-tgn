"""Independent synthetic and archived checks of threshold, tie and day arithmetic."""

import csv
import unittest

import numpy as np
import polars as pl
from census import JOINT
from detectors import REMOTE, SAMPLE, TAG
from report import cutoff, rank_day, ranking
from sklearn.metrics import average_precision_score
from verify import metrics, validate_ranks


class MetricTests(unittest.TestCase):
    def test_cutoff(self):
        x = np.zeros(2500)
        x[:4] = [0.9, 0.7, 0.7, 0.2]
        cut = cutoff(x, "test")
        self.assertEqual(cut["capacity"], 2)
        self.assertEqual(cut["above"], 1)
        self.assertFalse(cut["inclusive"])
        x[2] = 0.6
        self.assertTrue(cutoff(x, "test")["inclusive"])

    def test_boundaries(self):
        a = np.linspace(0.99, 0.6, 8)
        x = np.r_[a, [0.5, 0.5, 0.5, 0.5, 0.5, 0.1]]
        records = [dict(day=21, tick=1), dict(day=21, tick=2)]
        labels = np.zeros(len(x), int)
        labels[[8, 10]] = 1
        rules = [
            dict(name="include", inclusive=True, threshold=0.5),
            dict(name="exclude", inclusive=False, threshold=0.5),
        ]
        ranks = dict(day=21, **rank_day(x, [0.5, 0.5], rules))
        report = metrics(records, [0.5, 0.5], [ranks], rules)
        self.assertEqual(report["budgets"]["10"], [0, 2])
        self.assertEqual(report["rules"]["include"]["alerts"], 13)
        self.assertIsNone(report["rules"]["exclude"]["delay"])
        self.assertAlmostEqual(report["ap"], average_precision_score(labels, x))

    def test_complete_archive(self):
        val = pl.read_parquet(JOINT / "validation.parquet")
        test = pl.read_parquet(JOINT / "test.parquet")
        with (JOINT / "metrics.csv").open(newline="", encoding="utf-8") as f:
            reference = {
                r["model"] + "-" + r["seed"]: r for r in csv.DictReader(f) if r["split"] == "test"
            }
        times = test["timestamp"].to_numpy()
        days = times // 86400
        labels = test["label"].to_numpy().astype(np.uint8)
        flags = labels * TAG | SAMPLE | REMOTE
        tags = [dict(day=int(t // 86400), tick=int(t)) for t in times[labels > 0]]
        dates = {d: np.flatnonzero(days == d) for d in range(21, 30)}
        for name, r in reference.items():
            x = test[name].to_numpy()
            v = val[name].to_numpy()
            q = ranking(
                "thin-" + name,
                v,
                x,
                np.full(len(v), SAMPLE, dtype=np.uint8),
                flags,
                dates,
                cutoff(v, "original"),
                (x, days),
            )
            a = q["original"]
            b = q["cohorts"]["census"]
            validate_ranks(tags, q["tag_scores"], b, q["rules"])
            validate_ranks(tags, a["tags"], a["days"], q["rules"][:1])
            report = metrics(tags, q["tag_scores"], b, q["rules"])
            self.assertAlmostEqual(float(r["average_precision"]), report["ap"])
            self.assertEqual(int(r["alerts"]), report["rules"]["original"]["alerts"])
            self.assertEqual(64, report["rules"]["original"]["delay"])
            for missing in range(21, 30):
                sub = days != missing
                ap = average_precision_score(labels[sub], x[sub])
                self.assertAlmostEqual(
                    ap, metrics(tags, q["tag_scores"], b, q["rules"], omit=missing)["ap"]
                )
            b[0]["above"][0] = len(x) + 1
            with self.assertRaises(ValueError):
                validate_ranks(tags, q["tag_scores"], b, q["rules"])


if __name__ == "__main__":
    unittest.main()
