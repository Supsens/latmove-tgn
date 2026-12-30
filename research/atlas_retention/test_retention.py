"""Regression tests limited to the tagged-write audit and its post hoc crossing."""

import importlib.util
import itertools
import os
import struct
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from research.atlas_retention import verify as v  # noqa: E402
from research.atlas_retention import verify_mechanism as m  # noqa: E402

READY = all(importlib.util.find_spec(pkg) for pkg in ("torch", "numpy", "polars"))


class EvidenceTests(unittest.TestCase):
    def test_exact_reference_ranks_and_sparse_updates(self):
        # Exhaustively test all 6,561 before/after combinations on three score tiers.
        vectors = list(itertools.product((0.0, 0.5, 1.0), repeat=4))
        for before in vectors:
            q = v.Queue(struct.pack("<4f", *before), 0.5, {0, 2})
            old = [sum(other >= x for other in before) for x in before]
            for after in vectors:
                changes = [(i, y) for i, y in enumerate(after) if before[i] != y]
                row, tags = q.measure(changes, set(range(4)))
                last = [sum(other >= x for other in after) for x in after]
                self.assertEqual([t[1] for t in tags], last[::2])
                expected = (
                    sum(sum(other >= after[i] for other in after[::2]) / last[i] for i in (0, 2))
                    / 2
                )
                self.assertAlmostEqual(row["ap"], expected)
                for name, ids in (("tag", (0, 2)), ("other", (1, 3))):
                    self.assertEqual(row[name + "_better"], sum(last[i] < old[i] for i in ids))
                    self.assertEqual(row[name + "_worse"], sum(last[i] > old[i] for i in ids))
                    self.assertEqual(
                        row[name + "_lost"], sum(before[i] >= 0.5 > after[i] for i in ids)
                    )
                    self.assertEqual(
                        row[name + "_gained"], sum(before[i] < 0.5 <= after[i] for i in ids)
                    )

    def test_reject_nonlocal_update(self):
        q = v.Queue(struct.pack("<2f", 0.25, 0.75), 0.5, {0})
        with self.assertRaisesRegex(ValueError, "patch"):
            q.measure([(0, 0.5)], {1})

    def test_primary(self):
        self.assertEqual(v.verify(), (36, 108, 13174))

    def test_age_crossings(self):
        score, logit = m.verify()
        self.assertLess(score, 1e-5)
        self.assertLess(logit, 1e-4)

    @unittest.skipUnless((HERE.parent / "atlas_joint/joint.json").is_file(), "joint viewer data")
    def test_browser(self):
        from research.atlas_retention import make_browser

        self.assertEqual(make_browser.encoded(), (HERE / "mechanism/browser.json").read_bytes())


@unittest.skipUnless(READY, "requires project dependencies")
class ReplayTests(unittest.TestCase):
    def test_masked_refill_ties_and_loops(self):
        from research.atlas_retention import replay as r

        np, pl = r.np, r.pl
        events = pl.DataFrame(
            dict(
                timestamp=[1, 1, 2, 2, 2, 2, 2, 3, 3, 4, 5, 6],
                source_host=list("AABCAAAABCBA"),
                destination_host=list("BAAADBAABBAC"),
                authentication_type=["NTLM", "SSH", "Other"] * 4,
                logon_type=["Network", "Service"] * 6,
                success=[True, False, True, False] * 3,
            )
        )
        vocab = r.net.Vocabulary(("ntlm",), ("network",))
        base = r.net.encode(events, vocab)
        all_rows = np.ones(len(events), bool)
        options = r.candidate_lists(events, base, vocab, all_rows, 2)
        for seed in range(12):
            deleted = np.random.default_rng(seed).random(len(events)) < seed / 11
            enc, _ = r.rebuild(base, options, deleted, 2)
            for i in range(2, len(events)):
                keep = np.r_[np.flatnonzero(~deleted[:i]), i]
                direct = r.net.encode(events[keep], vocab)
                prior = direct.index[-1]
                expected = np.where(prior >= 0, keep[prior], -1)
                np.testing.assert_array_equal(enc.index[i], expected)
                np.testing.assert_array_equal(enc.role[i], direct.role[-1])
        with self.assertRaisesRegex(ValueError, "passive"):
            r.candidate_lists(events.with_columns(label=pl.lit(0)), base, vocab, all_rows, 2)

    def test_hybrid_swaps_only_common_slots(self):
        from research.atlas_retention import mechanism as mech

        t = mech.torch
        x = t.zeros((1, 2))
        before = t.ones((1, 2, 4, 3))
        after = before * 3
        mask = t.tensor([[[1, 1, 0, 0], [1, 0, 0, 0]]], dtype=t.bool)
        present = t.tensor([[[1, 0, 1, 0], [1, 1, 0, 0]]], dtype=t.bool)
        _, result, valid = mech.swap_ages((x, before, mask), (x, after, present), "source")
        self.assertTrue(t.equal(mask, valid))
        expected = before.clone()
        expected[0, 0, 0, -1] = 3
        self.assertTrue(t.equal(expected, result))
        self.assertTrue(t.all(before == 1))
        self.assertEqual(mech.allocations(0, 1, 2, 5), (2, 3, 2))

    @unittest.skipUnless(os.environ.get("ATLAS_RETENTION_REPEAT") == "1", "opt-in CPU replay")
    def test_rebuild(self):
        from research.atlas_retention import make_browser, mechanism, replay

        with TemporaryDirectory(dir=HERE) as temp:
            primary, extra = Path(temp) / "results", Path(temp) / "mechanism"
            replay.replay(primary)
            self.assertEqual(v.verify(primary, inputs=True), (36, 108, 13174))
            mechanism.run(extra)
            m.verify(extra, primary)
            (extra / "browser.json").write_bytes(make_browser.encoded())
            for folder in (primary, extra):
                released = HERE / folder.name
                self.assertEqual(
                    {f.name: v.sha(f.read_bytes()) for f in folder.iterdir()},
                    {f.name: v.sha(f.read_bytes()) for f in released.iterdir()},
                )


if __name__ == "__main__":
    unittest.main()
