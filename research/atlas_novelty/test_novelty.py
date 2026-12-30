"""Boundary and tampering tests. No model framework or private inputs required."""

import gzip
import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit import assemble, average_precision, calibrate, decisions, feature_check, mask_check
from protocol import HERE, TEST, Row, partitions, read, removals
from tables import aggregate, compare, evaluate, exposure


def event(i, t, src="a", dst="b", path="", step=0):
    return Row(
        i, t, src, dst, "Kerberos", "Network", True, int(bool(path)), "synthetic", path, step
    )


class Boundaries(unittest.TestCase):
    def test_floor_and_ties(self):
        self.assertEqual(calibrate([1.0] * 19)["target_alert_count"], 0)
        self.assertEqual(calibrate([1.0] * 19)["threshold_semantics"], "strict")
        strict = calibrate([0.9, 0.8, 0.8] + [0.0] * 37)
        self.assertEqual(
            (strict["achieved_alert_count"], strict["threshold_semantics"]), (1, "strict")
        )
        inclusive = calibrate([0.9, 0.9] + [0.0] * 38)
        self.assertEqual(
            (inclusive["achieved_alert_count"], inclusive["threshold_semantics"]), (2, "inclusive")
        )

    def test_tied_average_precision(self):
        rows = [event(0, 1, path="p"), event(1, 2), event(2, 3, path="q")]
        scores = {0: 0.8, 1: 0.8, 2: 0.1}
        self.assertAlmostEqual(average_precision(rows, scores), (1 / 2 + 2 / 3) / 2)
        self.assertEqual(average_precision(rows, scores), average_precision(rows[::-1], scores))
        self.assertIsNone(average_precision([rows[1]], scores))

    def test_first_encounter_ties(self):
        rows = [event(i, 0 if i < 2 else i) for i in range(51)]
        bands = exposure(rows)
        self.assertEqual([len(g) for g in bands.values()], [2, 8, 40, 1])
        self.assertEqual(bands["0"], rows[:2])

    def test_mask_cannot_read_test(self):
        with self.assertRaises(ValueError):
            removals("v1", "withheld", "Kerberos", [(0, TEST, "Kerberos", "Network")])

    def test_beam_gap_ties_cycles_and_maximality(self):
        rows = [
            event(0, 0),
            event(1, 0, "b", "c"),
            event(2, 1800, "b", "d"),
            event(3, 1801, "b", "e"),
            event(4, 1801, "d", "a"),
            event(5, 1802, "d", "f"),
        ]
        scores = {r.i: 0.8 for r in rows}
        paths = assemble(rows, scores, scores.keys())
        self.assertIn((0, 2, 5), paths)
        self.assertIn((2, 4), paths)
        self.assertNotIn((0, 2), paths)
        self.assertNotIn((0, 2, 4), paths)
        self.assertNotIn((0, 1), paths)
        self.assertNotIn((0, 3), paths)

    def test_global_beam_and_lexical_ties(self):
        rows = [event(0, 0)] + [event(i, 1, "b", str(i)) for i in range(1, 24)]
        scores = {r.i: 0.7 for r in rows}
        paths = assemble(rows, scores, scores.keys())
        self.assertEqual(paths, [(0, i) for i in sorted(range(1, 24), key=str)[:20]])

    def test_delay_denominator_and_ceiling(self):
        rows = [
            event(0, 0, "a", "b", "one", 1),
            event(1, 300, "b", "c", "one", 2),
            event(2, 350, "d", "e", "two", 1),
            event(3, 800, "e", "f", "two", 2),
            event(4, 900),
        ]
        scores = {r.i: 0.8 for r in rows}
        a = evaluate(rows, 42, scores, {1}, [])
        b = evaluate(rows, 42, scores, {2, 3}, [(2, 3)])
        summary = aggregate([a])
        self.assertEqual(summary["delay_n"], 1)
        self.assertEqual(summary["within300"], 1)
        self.assertEqual(summary["hit_rate"], 0.5)
        self.assertEqual(summary["median_delay_s"], 300)
        self.assertIsNone(aggregate([evaluate(rows, 42, scores, set(), [])])["median_delay_s"])
        self.assertEqual(b.counts["exact"], 1)
        self.assertEqual(b.counts["adjacent"], 1)
        self.assertEqual(b.counts["all_alerted"], 1)
        missed = evaluate(rows, 42, scores, {2, 3}, [])
        self.assertEqual(missed.counts["exact"], 0)
        self.assertEqual(missed.counts["all_alerted"], 1)
        paired = compare(
            [evaluate(rows, s, scores, {1}, []) for s in (42, 43, 44)],
            [evaluate(rows, s, scores, {2, 3}, [(2, 3)]) for s in (42, 43, 44)],
        )
        self.assertEqual(
            (paired["hits_both"], paired["hits_gained"], paired["hits_lost"]), (0, 3, 3)
        )


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ledger = json.loads(gzip.decompress((HERE / "results/ledger.json.gz").read_bytes()))
        cls.rows = read("v1", ledger["csv"]["v1"].encode())
        cls.fit = next(f for f in ledger["fits"] if f["key"] == ["v1", "withheld", "NTLM", 42])
        cls.parts = partitions(cls.rows, "v1", "withheld", "NTLM")

    def test_covariates_only_and_hourly_balance(self):
        full = partitions(self.rows, "v1", "full", "all")
        volume = partitions(self.rows, "v1", "volume", "NTLM")
        mask_check(full, self.parts, volume, "NTLM")
        masked = [replace(r, label=1 - r.label, path="", family="other", step=0) for r in self.rows]
        for arm, reference in (("volume", volume), ("withheld", self.parts)):
            parts = partitions(masked, "v1", arm, "NTLM")
            self.assertEqual(
                [[r.i for r in p] for p in parts], [[r.i for r in p] for p in reference]
            )
        feature_check(parts, self.fit["design"])

    def test_modified_scaler_rejected(self):
        changed = dict(self.fit["design"], mean=[0.0] * 11)
        with self.assertRaisesRegex(ValueError, "Training mean"):
            feature_check(self.parts, changed)

    def test_modified_validation_and_paths_rejected(self):
        item = self.fit["TGN"]
        tamper = dict(item, validation=[0.0] * len(item["validation"]))
        with self.assertRaisesRegex(ValueError, "Validation rule"):
            decisions(tamper, self.parts, "TGN")
        with self.assertRaisesRegex(ValueError, "Predicted sequences"):
            decisions(dict(item, paths=[[1, 1]]), self.parts, "TGN")


if __name__ == "__main__":
    unittest.main()
