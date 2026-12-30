"""Independent tests using constructed ties and the archived, enriched test population."""

import unittest
from collections import Counter
from itertools import pairwise

import check_ties as audit
import numpy as np
import polars as pl
import ties
from census import DAY, JOINT, V3, WINDOW
from check_history import flow_by_time, online
from history import Carry, vectorize
from report import cutoff, rank_day
from sklearn.metrics import average_precision_score


class AuditTest(unittest.TestCase):
    def test_pruned_warmup(self):
        """Test cross-window completions and cutoff ties with absent hosts."""
        rng = np.random.default_rng(74)
        times = [2, 8, 100, WINDOW, WINDOW + 1, 2 * WINDOW, 2 * WINDOW + 1]
        ticks = np.repeat(times, [2, 40, 120, 10, 19, 7, 8]).astype(np.uint32)
        n = len(ticks)
        frame = pl.DataFrame(
            dict(
                id=np.arange(n, dtype=np.uint32),
                tick=ticks,
                src=rng.integers(0, 4, n, dtype=np.uint32),
                dst=rng.integers(0, 5, n, dtype=np.uint32),
                auth=np.zeros(n, dtype=np.uint8),
                logon=np.zeros(n, dtype=np.uint8),
                fail=np.zeros(n, dtype=np.uint8),
            )
        )
        flow = frame.select("src", "dst").with_columns(
            end=ticks - 1,
            tcp=np.ones(n, dtype=np.uint8),
            udp=np.zeros(n, dtype=np.uint8),
            bytes=np.arange(n, dtype=np.uint64),
        )
        flow = flow.select("end", "src", "dst", "bytes", "tcp", "udp")

        class FakeReader:
            names = range(6)
            empty = flow[:0]

            def parts(self, kind, j):
                source, key = (frame, "tick") if kind == "auth" else (flow, "end")
                chunk = source.filter(pl.col(key) // WINDOW == j)
                # The auth table can split a tied update across I/O parts.
                for i in range(0, len(chunk), 3):
                    yield chunk[i : i + 3]

        ref = (Carry(), Carry())
        ties.ordered_pair(frame, vectorize(frame, flow_by_time(flow, frame)), ref)
        actual, total = ties.warm(FakeReader(), 3, vars(ref[0]))
        self.assertEqual(total, n)
        for a, b in zip(actual, ref, strict=True):
            ties.state_matches(a, vars(b))

    def test_identical_multisets(self):
        """Distinguish a permutation, equal messages at distinct IDs and a real change."""
        rng = np.random.default_rng(8823)
        n = 2000
        frame = pl.DataFrame(
            dict(
                id=np.arange(n, dtype=np.uint32),
                tick=np.repeat(np.arange(50), 40).astype(np.uint32),
                src=rng.integers(0, 5, n, dtype=np.uint32),
                dst=rng.integers(0, 5, n, dtype=np.uint32),
                auth=rng.integers(0, 2, n, dtype=np.uint8),
                logon=rng.integers(0, 2, n, dtype=np.uint8),
                fail=np.zeros(n, dtype=np.uint8),
            )
        )
        f = rng.integers(0, 2, (n, 4)) * rng.binomial(1, 0.3, (n, 1))
        pair = (Carry(), Carry())
        x = vectorize(frame, f)
        earlier = online(frame, np.ones(n, bool), False)
        changed = online(frame, np.ones(n, bool), True)
        expected = []
        for i in range(n):
            mask = 0
            for side in (0, 1):
                a, b = earlier[0][i, side], changed[0][i, side]
                if list(a) != list(b):
                    mask |= 1
                if sorted(a) != sorted(b):
                    mask |= 2
                tokens = []
                for idx, role in (earlier, changed):
                    tokens.append(
                        [
                            (j // 40, r, x[j].tobytes())
                            for j, r in zip(idx[i, side], role[i, side], strict=True)
                            if j >= 0
                        ]
                    )
                if tokens[0] != tokens[1]:
                    mask |= 4
                if Counter(tokens[0]) != Counter(tokens[1]):
                    mask |= 8
            expected.append(mask)
        actual = []
        for part in (slice(0, 120), slice(120, 1000), slice(1000, None)):
            a, b, perm = ties.ordered_pair(frame[part], x[part], pair)
            actual.extend(ties.differences(a, b, perm))
        self.assertEqual(actual, expected)
        self.assertEqual(set(expected), {0, 1, 3, 5, 7, 15})

    def test_decisions_and_bounds(self):
        t = np.zeros(3200, dtype=np.float32)
        t[:4] = [0.7, 0.6, 0.6, 0.6]
        rule = cutoff(t, "census")
        self.assertFalse(rule["inclusive"])
        self.assertEqual(sum(audit.decisions(t.tolist(), rule)), 1)
        t[3] = 0
        rule = cutoff(t, "census")
        self.assertTrue(rule["inclusive"])
        self.assertEqual(sum(audit.decisions(t.tolist(), rule)), 3)
        self.assertAlmostEqual(audit.describe([0.5, 0.5, 0.5], [1, 2], [rule])["ap"], 2 / 3)

    def test_archive_scores_and_portable_reduction(self):
        """Exercise the production-size format in memory. Perturbations are synthetic."""
        old = pl.read_parquet(JOINT / "test.parquet")
        ids = old["event_id"].to_numpy()
        days = old["timestamp"].to_numpy() // DAY
        truth = old["label"].to_numpy().astype(bool)
        tags = [dict(id=str(i)) for i in ids[truth]]
        flags = np.zeros(len(old), np.uint8)
        flags[::97] = 15
        flags[truth] = 15
        starts = [149156214] + [int(ids[days == d][0]) for d in range(22, 30)] + [215755807]
        coverage = [{} for _ in range(21)]
        obs = []
        for d, (lo, hi) in enumerate(pairwise(starts), 21):
            n = hi - lo
            hist = np.bincount(flags[days == d], minlength=16)
            m = int(hist.sum())
            hist[0] += n - m
            coverage.append(dict(rows=n, sampled=m, hashes={f"scores{d:02d}.f32": "test"}))
            obs.append(
                dict(day=d, rows=n, sampled=m, first=lo, histogram=hist.tolist(), score_hash="test")
            )
        data = dict(
            ids=ties.pack(np.diff(ids, prepend=0), "<u4"),
            flags=ties.pack(flags, "u1"),
            observations=obs,
            scores={},
            weights={},
        )
        main = dict(tags=tags, models={})
        info = dict(coverage=coverage, models={})
        expected = {}
        for key, digest in audit.THIN.items():
            model = key.removeprefix("thin-")
            v = old[model].to_numpy().astype("<f4")
            cut = V3["models"][model]["rule"]["threshold"]
            rules = [dict(name="census", threshold=cut, inclusive=True)]
            daily = [dict(day=d, **rank_day(v[days == d], v[truth], rules)) for d in range(21, 30)]
            flipped = v.copy()
            flipped[flags == 15] = 1 - flipped[flags == 15]
            for name in (key, "intact-" + model):
                main["models"][name] = dict(
                    tag_scores=v[truth].tolist(), rules=rules, cohorts={"sample": daily}
                )
                data["weights"][name] = digest
                if name.startswith("intact"):
                    info["models"][name] = dict(sha=digest)
                data["scores"][name] = dict(
                    original=ties.pack(v, "<f4"),
                    layout=ties.pack(np.zeros(len(v)), "<u4"),
                    order=ties.pack(flipped.view("<u4") ^ v.view("<u4"), "<u4"),
                )
                expected[name] = (
                    average_precision_score(truth, v),
                    average_precision_score(truth, flipped),
                    int(np.count_nonzero((v >= cut) != (flipped >= cut))),
                )
        actual = audit.summarize(data, main, info)
        for key, rec in actual["models"].items():
            p, q, k = expected[key]
            self.assertAlmostEqual(p, rec["forward"]["ap"])
            self.assertAlmostEqual(q, rec["reverse"]["ap"])
            self.assertEqual(rec["paired"]["flips"]["census"]["rows"], k)
            self.assertEqual(rec["layout"]["maximum"], 0)


if __name__ == "__main__":
    unittest.main()
