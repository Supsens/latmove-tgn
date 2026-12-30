"""Controlled fixtures. No network, training, or writing to the release directories."""

import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from research.atlas_new_transfer import score, verify  # noqa: E402

np = score.np
CACHE = os.environ.get("ATLAS_UNRAVELED_CACHE")


def validation(*, tie):
    return dict(
        name="census",
        threshold=0.75,
        n=47686891,
        capacity=47686,
        above=47684,
        equal=tie,
        restoredValidation=[47684, tie],
        inclusive=tie <= 2,
    )


class RuleTest(unittest.TestCase):
    def test_capacity_boundary(self):
        for tie, inclusive in [(2, True), (3, False)]:
            original = validation(tie=tie)
            rule = score.census_rule([{"name": "original"}, {"name": "sample"}, original])
            verify.calibration(rule)
            self.assertIs(rule["inclusive"], inclusive)
            with self.assertRaises(ValueError):
                verify.calibration(dict(rule, inclusive=not inclusive))
            with self.assertRaises(ValueError):
                score.census_rule([dict(original, inclusive=not inclusive)])

    def test_bad_ledger(self):
        item = validation(tie=2)
        for options in [
            [dict(name="sample")],
            [item, item],
            [dict(item, n=100052)],
            [dict(item, capacity=100)],
            [dict(item, restoredValidation=[0, 0])],
        ]:
            with self.assertRaises(ValueError):
                score.census_rule(options)

    def test_unavailable_release_cannot_produce_results(self):
        with self.assertRaisesRegex(ValueError, "Completed continuous"):
            score.census(HERE / "missing-release", None, {})

    def test_original_receipt(self):
        design, old = verify.parity()
        self.assertEqual(list(old), ["synthetic", "unraveled", "rba"])
        self.assertEqual(sum(len(v) for v in old.values()), 18)
        self.assertEqual(design["sites"]["unraveled"]["events"], 3448)


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.y = np.array([True, False, True, False])
        self.values = np.array([1.0, 0.75, 0.75, 0.75])

    def test_ties_and_alerts(self):
        for size, alerts in [(2, 4), (3, 1)]:
            rule = score.census_rule([validation(tie=size)])
            row, data, _ = score.evaluate("fixture", "A", self.y, self.values, rule)
            verified = verify.metrics("fixture", "A", data, 4, 2, rule)
            verify.compare(row, verified, "metrics")
            self.assertEqual((row["alerts"], row["ap"], row["auc"]), (alerts, 0.75, 0.75))
            for a, b in [(2, 2), (1, 1), (0, 4), (0, 1)]:
                bad = dict(data, above=a, equal=b)
                with self.assertRaises(ValueError):
                    verify.metrics("fixture", "A", bad, 4, 2, rule)
            changed = dict(data, rank=dict(data["rank"], flags=verify.alert_bits(4, 2)))
            with self.assertRaises(ValueError):
                verify.metrics("fixture", "A", changed, 4, 2, rule)

    def test_bit_packing(self):
        for n in (1, 7, 8, 9, 65):
            for k in range(n + 1):
                self.assertEqual(verify.unpack(verify.alert_bits(n, k), n), "1" * k + "0" * (n - k))
        with self.assertRaises(ValueError):
            verify.unpack("/w==", 7)

    def test_paired_tables(self):
        # Controlled permutations to exercise all fit-pair slots without loading checkpoints.
        inputs = {fit: np.roll(self.values, i % 4) for i, fit in enumerate(verify.FITS)}
        rules = {
            fit: score.census_rule([validation(tie=2 + i % 2)]) for i, fit in enumerate(verify.FITS)
        }
        runs, pairs, ledger, summary = score.evaluate_site(
            "fixture", self.y, inputs, rules, verify.PAIRS
        )
        validated = {}
        for row in runs:
            fit = row["fit"]
            data = ledger["fits"][fit]
            validated[fit] = verify.metrics("fixture", fit, data, 4, 2, rules[fit])
            verify.compare(row, validated[fit], "run")
        self.assertEqual((len(runs), len(pairs)), (12, 6))
        for row in pairs:
            key = row["pair"]
            cells = ledger["paired"][key]
            before, after = validated["thin-" + key], validated["intact-" + key]
            actual = verify.contrast("fixture", key, cells, before, after)
            verify.compare(row, actual, "paired")
            cells[5] += 1
            with self.assertRaises(ValueError):
                verify.contrast("fixture", key, cells, before, after)
        for variant in ("auth", "joint"):
            verify.compare(summary[variant], verify.summary(validated, variant), "summary")

    def test_rank_controls(self):
        rng = np.random.default_rng(42)
        for n in (5, 31, 50, 513, 2020):
            y = rng.random(n) > 0.5
            y[0], y[1] = True, False
            for tie in (2, 3):
                s = rng.integers(0, 5, size=n) / 4
                rule = score.census_rule([validation(tie=tie)])
                report, data, _ = score.evaluate("fixture", "A", y, s, rule)
                checked = verify.metrics("fixture", "A", data, n, int(y.sum()), rule)
                verify.compare(report, checked, "randomized ranks")

    def test_time_and_field_controls(self):
        frame = score.pl.DataFrame(
            {
                "timestamp": [1, 2, 2, 3],
                "source_host": ["a"] * 4,
                "destination_host": ["b"] * 4,
                "authentication_type": ["NTLM"] * 4,
                "logon_type": ["Network"] * 4,
                "success": [True] * 4,
            }
        )
        vocab = score.net.Vocabulary(("ntlm",), ("network",))

        class Probe(score.torch.nn.Module):
            def forward(self, x, messages, mask):
                if x[:, -4:].any() or messages[..., -6:-2].any():
                    raise AssertionError("flow leakage")
                return mask.sum((1, 2)).float()

        model = {"probe": Probe()}
        output = score.score_clock(frame, 1, vocab, model)["probe"]
        expected = score.torch.sigmoid(score.torch.tensor([2.0, 2.0, 6.0])).numpy()
        np.testing.assert_array_equal(output, expected)
        with self.assertRaises(ValueError):
            score.score_clock(frame, 2, vocab, model)
        with self.assertRaises(ValueError):
            score.score_clock(frame.with_columns(label=score.pl.lit(0)), 1, vocab, model)

    @unittest.skipUnless(CACHE, "Set ATLAS_UNRAVELED_CACHE for original checkpoint replay")
    def test_actual_parity(self):
        score.run(Path(CACHE), None, HERE / "parity.json", dry=True)


if __name__ == "__main__":
    score.torch.set_num_threads(2)
    unittest.main()
