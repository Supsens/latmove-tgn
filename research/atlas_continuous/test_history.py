"""Engineering tests with constructed histories and optional raw prefix check."""

import os
import unittest
from itertools import pairwise
from pathlib import Path

import numpy as np
import polars as pl
from census import V3, completions, logons, parse, sampled
from detectors import AMBIGUOUS, CURRENT, REMOTE, SAMPLE, SOURCE, TAG, Panel, configure, net
from history import Carry, FlowWindow, Reader, vectorize


def reference_frame(f, flow):
    decoded = pl.DataFrame(
        dict(
            timestamp=f["tick"],
            source_host=f["src"].cast(pl.String),
            destination_host=f["dst"].cast(pl.String),
            authentication_type=[["other", *V3["auth"]][i] for i in f["auth"]],
            logon_type=[["other", *V3["logon"]][i] for i in f["logon"]],
            success=(f["fail"] == 0),
        )
    )
    vocab = net.Vocabulary(tuple(V3["auth"]), tuple(V3["logon"]))
    enc = net.encode(decoded, vocab)
    extra = np.column_stack([np.log1p(flow[:, :2]) / np.array([5, 15]), flow[:, 2:]]).astype(
        np.float32
    )
    enc.current = np.column_stack([enc.current, extra])
    return enc


def compare(test, items, network=True):
    batches = list(items)
    full = pl.concat([f for f, _ in batches])
    flow = np.vstack([x for _, x in batches])
    ref = reference_frame(full, flow)
    if network:
        panel = Panel(None, None, pilot=True)
    carry = Carry()
    cursor = 0
    for b, actual in batches:
        enc = carry.encode(b, vectorize(b, actual))
        targets = np.arange(len(b))
        ix = ref.index[cursor : cursor + len(b)]
        original = full["id"].to_numpy()
        np.testing.assert_array_equal(
            np.where(enc.index < 0, -1, enc.event[enc.index].astype(np.int64)),
            np.where(ix < 0, -1, original[ix].astype(np.int64)),
        )
        np.testing.assert_array_equal(enc.role, ref.role[cursor : cursor + len(b)])
        for p in range(0, len(b), 4096):
            k = targets[p : p + 4096]
            for expected, observed in zip(ref.gather(k + cursor), enc.gather(k), strict=True):
                np.testing.assert_array_equal(expected, observed)
        if network:
            # Label flags and arm order may not change predictions.
            zero = np.zeros(len(b), dtype=np.uint8)
            original_input = enc.current.copy()
            output = panel.predict(enc, zero)
            np.testing.assert_array_equal(original_input, enc.current)
            extra = panel.predict(
                enc, zero + (TAG | SAMPLE | REMOTE | AMBIGUOUS | CURRENT | SOURCE)
            )
            np.testing.assert_array_equal(output[:, :-2], extra[:, :-2])
            for key in ["thin-joint-42", "thin-auth-42"]:
                x = ref.current[:, -4:].copy()
                if "auth" in key:
                    ref.current[:, -4:] = 0
                predicted = net.predict(panel.models[key], ref, cursor + targets)
                np.testing.assert_allclose(
                    output[:, list(panel.models).index(key)], predicted, rtol=0, atol=2e-7
                )
                ref.current[:, -4:] = x
        cursor += len(b)
    test.assertEqual(cursor, len(full))


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        configure()

    def test_random_ties(self):
        rng = np.random.default_rng(42)
        n = 10027
        t = np.repeat(np.arange(1, n // 11 + 2), 11)[:n]
        f = pl.DataFrame(
            dict(
                id=np.arange(n, dtype=np.uint32),
                tick=t.astype(np.uint32),
                src=rng.integers(0, 15, n, dtype=np.uint32),
                dst=rng.integers(0, 15, n, dtype=np.uint32),
                auth=rng.integers(0, 3, n, dtype=np.uint8),
                logon=rng.integers(0, 3, n, dtype=np.uint8),
                fail=rng.integers(0, 2, n, dtype=np.uint8),
            )
        )
        flow = rng.uniform(0, 1, (n, 4))
        # Test tied records carrying different flow values, sparse carry-over and rare self-loops.
        cuts = [0, 11, 33, 660, 5060, n]
        compare(self, [(f[a:b], flow[a:b]) for a, b in pairwise(cuts)])

    def test_flow_ingestion(self):
        raw = b"""0,1,A,7,B,8,06,3,590
1,0,B,0,A,8,17,12,7
1,-2,A,7,B,8,6,3,4
1,0,A,7,B,8,6,-3,4
1,1,A,7,B,8,6,3,-4
1,1,A,7,B,8,other,3,4
2,2592000,A,7,B,8,17,1,1
"""
        counts = dict(scanned=0, invalid=0)
        f = completions(parse(raw, "flows", counts))
        self.assertEqual(counts, dict(scanned=7, invalid=4))
        self.assertEqual(
            f.select("end", "bytes", "tcp", "udp").rows(), [(1, 590, 1, 0), (1, 7, 0, 1)]
        )

    def test_auth_ingestion(self):
        raw = b""" 1 , A ,B, left ,right,NTLM,Network, LogOn , Success
1,A,B,C,D,NTLM,Network,LogOff,Success
2,A,B,C,D,NTLM,Network,LogOn,Failure
"""
        hits = {(1, "A", "left", "right"): []}
        x = logons(parse(raw, "auth"), 17, [1], hits)
        self.assertEqual(hits[(1, "A", "left", "right")], [17])
        self.assertEqual(x.select("id", "fail").rows(), [(17, 0), (18, 1)])

    def test_flow_bounds(self):
        rows = pl.DataFrame(
            {
                "src": [2, 2, 2, 2, 2, 4],
                "dst": [4, 4, 4, 4, 4, 2],
                "end": [1900, 100, 99, 101, 101, 100],
                "tcp": [1, 1, 1, 1, 0, 0],
                "udp": [0, 0, 0, 0, 1, 1],
                "bytes": [8, 7, 2, 11, 5, 9],
            }
        )
        window = FlowWindow(rows)
        a = window.lookup(
            np.array([2, 2, 2, 4, 5]),
            np.array([4, 4, 4, 2, 6]),
            np.array([1900, 101, 100, 1900, 9]),
        )
        np.testing.assert_allclose(
            a, [[3, 23, 2 / 3, 1 / 3], [2, 9, 1, 0], [1, 2, 1, 0], [1, 9, 0, 1], [0] * 4]
        )

    def test_one_row(self):
        line = pl.DataFrame(
            dict(id=[3], tick=[11], src=[2], dst=[2], auth=[1], logon=[1], fail=[0])
        )
        compare(self, [(line, np.zeros((1, 4)))])
        carry = Carry()
        carry.encode(line, vectorize(line, np.zeros((1, 4))))
        with self.assertRaises(ValueError):
            carry.encode(line, vectorize(line, np.zeros((1, 4))))

    @unittest.skipUnless(os.environ.get("ATLAS_PILOT"), "Supply matching pilot extraction")
    def test_archive(self):
        rdr = Reader(Path(os.environ["ATLAS_PILOT"]), pilot=True)
        window = rdr.window(0)
        sample, _ = sampled()
        batches = []
        for f in rdr.chunks(0, limit=18000):
            flow = window.lookup(f["src"].to_numpy(), f["dst"].to_numpy(), f["tick"].to_numpy())
            ids = f["id"].to_numpy()
            common = sample.filter(sample["event_id"].is_between(int(ids[0]), int(ids[-1])))
            np.testing.assert_array_equal(
                common.select(V3["flow"]).to_numpy(), flow[common["event_id"].to_numpy() - ids[0]]
            )
            batches.append((f, flow))
            if len(batches) == 4:
                break
        compare(self, batches)


if __name__ == "__main__":
    unittest.main()
