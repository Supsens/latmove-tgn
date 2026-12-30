"""Focused causal-index, sampling and ledger regression tests."""

import base64
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from research.atlas_external_history import verify as v  # noqa: E402

REPLAY_AVAILABLE = all(importlib.util.find_spec(pkg) for pkg in ("numpy", "torch", "polars"))
if REPLAY_AVAILABLE:
    import numpy as np
    import polars as pl

    from research.atlas_external_history import replay as r


def bits(value):
    return base64.b64encode(bytes([int(value.ljust(8, "0"), 2)])).decode()


class EvidenceTests(unittest.TestCase):
    def test_complete_score_groups_only(self):
        rank = dict(labels=bits("1100"), ends=bits("1001"), flags=bits("1000"))
        self.assertEqual(v.rank_metrics(rank, 4, 2), dict(ap=0.75, alerts=1, hits=1))
        with self.assertRaisesRegex(ValueError, "split score tie"):
            v.rank_metrics(dict(rank, flags=bits("1100")), 4, 2)
        with self.assertRaisesRegex(ValueError, "padding"):
            v.unpack(bits("10001"), 4)

    def test_impossible_score_directions(self):
        cells = [0] * 40
        cells[26] = 1
        with self.assertRaisesRegex(ValueError, "gain without a rise"):
            v.shifts(cells, 1, 1, {}, {})

    def test_deletion_keeps_other_scores(self):
        self.assertEqual(v.deletion([2, 2, 10], 2), 1.0)
        self.assertEqual(v.deletion([2, 2, 10], 0), (1 + 2 / 9) / 2)
        self.assertEqual(v.deletion([4, 4, 4], 1), 2 / 3)

    def test_released(self):
        self.assertEqual(v.verify(), (450, 528))


@unittest.skipUnless(REPLAY_AVAILABLE, "requires project dependencies")
class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vocab = r.net.Vocabulary(("ntlm",), ("network",))
        cls.frame = pl.DataFrame(
            dict(
                timestamp=[1, 2, 2, 2, 2, 2, 2, 3, 4, 4, 5, 6],
                source_host=list("AABCAAAABCBA"),
                destination_host=list("BAAADBAABBAC"),
                authentication_type=["NTLM", "SSH", "Other"] * 4,
                logon_type=["Network", "Service"] * 6,
                success=[True, False, True, False] * 3,
            )
        )

    def test_filtered_prefix_oracle(self):
        # Compare every target against an independently rebuilt original encoder
        # on just the retained prefix plus that target, including skipped writes.
        clock = r.Clock(self.frame, 1, self.vocab)
        rng = np.random.default_rng(810)
        for chance in (0, 0.2, 0.7, 1):
            mask = rng.random(len(clock.ids)) < chance
            enc = clock.encode(mask)
            writes = np.r_[True, mask]
            for i in clock.ids:
                keep = np.r_[np.flatnonzero(writes[:i]), i]
                reference = r.net.encode(self.frame[keep], self.vocab)
                local = reference.index[-1]
                expected = np.where(local >= 0, keep[local], -1)
                np.testing.assert_array_equal(enc.index[i], expected)
                np.testing.assert_array_equal(enc.role[i], reference.role[-1])
                np.testing.assert_array_equal(enc.current[i, :-4], reference.current[-1])
            self.assertFalse(enc.current[:, -4:].any())

    def test_suffix_and_same_second_write_invariance(self):
        left = r.Clock(self.frame.head(8), 1, self.vocab)
        right = r.Clock(self.frame, 1, self.vocab)
        a = left.encode(np.array([1, 0, 0, 1, 1, 0, 0], bool))
        b = right.encode(np.array([1, 0, 0, 1, 1, 0, 1, 1, 1, 0, 1], bool))
        np.testing.assert_array_equal(a.index, b.index[:8])
        np.testing.assert_array_equal(a.role, b.role[:8])
        c = left.encode(np.ones(7, bool))
        np.testing.assert_array_equal(a.index[:7], c.index[:7])
        self.assertTrue((a.index[1:7, :, 0] == 0).any())

    def test_no_annotation_or_tied_warm_boundary(self):
        with self.assertRaisesRegex(ValueError, "passive fields"):
            r.Clock(self.frame.with_columns(label=pl.lit(1)), 0, self.vocab)
        with self.assertRaisesRegex(ValueError, "warm-up boundary"):
            r.Clock(self.frame, 2, self.vocab)

    def test_blind_schedules_and_causal_label_schedule(self):
        labels = np.zeros(107, bool)
        labels[[4, 35, 104]] = True
        changed = labels.copy()
        changed[[35, 104, 47, 74]] ^= True
        a = dict(r.selectors("unraveled", 7, 1, labels))
        b = dict(r.selectors("unraveled", 7, 1, changed))
        for rate in (1, 10):
            for arm in ("uniform", "matched"):
                np.testing.assert_array_equal(a[rate][arm], b[rate][arm])
            np.testing.assert_array_equal(a[rate]["tagged"][:35], b[rate]["tagged"][:35])
            self.assertTrue(a[rate]["tagged"][labels].all())
            self.assertEqual(a[rate]["matched"].sum(), a[rate]["tagged"].sum())
        for arm in r.ARMS:
            self.assertTrue(a[10][arm][a[1][arm]].all())

    @unittest.skipUnless(os.environ.get("ATLAS_EXTERNAL_HISTORY_REPEAT") == "1", "opt-in replay")
    def test_complete_repeat(self):
        with TemporaryDirectory(dir=HERE) as temp:
            folder = Path(temp)
            r.replay(folder)
            self.assertEqual(v.verify(folder, inputs=True), (450, 528))
            for name in (*v.OUTPUTS, "receipt.json"):
                self.assertEqual(
                    (folder / name).read_bytes(), (HERE / "results" / name).read_bytes()
                )


if __name__ == "__main__":
    unittest.main()
