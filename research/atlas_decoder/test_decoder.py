"""Boundary examples and reproducibility checks for the mixed-stream analysis."""

import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decoder  # noqa: E402
import verify  # noqa: E402


def edge(t, source, destination, account="a"):
    return decoder.Observation(t, source, destination, "protocol", "logon", account)


class DecoderTests(unittest.TestCase):
    def test_strict_time_and_no_cycle(self):
        pool = decoder.Inventory(
            {
                10: edge(10, "A", "B"),
                11: edge(10, "B", "C"),
                12: edge(1810, "B", "C"),
                13: edge(1811, "B", "D"),
                14: edge(1811, "C", "A"),
            }
        )
        self.assertEqual(set(pool.paths), {(10, 12), (12, 14)})
        self.assertEqual(pool.base[10, 12][2], 0)

    def test_boundary_even_at_maximum_length(self):
        chain = {i: edge(i, str(i), str(i + 1)) for i in range(7)}
        pool = decoder.Inventory(chain)
        self.assertAlmostEqual(pool.base[1, 2, 3, 4, 5][2], 1.0986122886681098)
        self.assertEqual(max(map(len, pool.paths)), 5)
        self.assertEqual(len(pool.paths), 6 + 5 + 4 + 3)

    def test_no_ids_or_accounts_in_primary_ranking(self):
        chain = {i: edge(i, str(i), str(i + 1)) for i in range(8)}
        changed = {10 - i: e._replace(account=f"unique-{i}") for i, e in chain.items()}
        a, b = decoder.Inventory(chain), decoder.Inventory(changed)
        self.assertEqual(a.paths, [tuple(10 - i for i in p) for p in b.paths])
        xa = a.matrix(dict.fromkeys(chain, 0.3))
        xb = b.matrix(dict.fromkeys(changed, 0.3))
        for p, q in zip(a.paths, b.paths, strict=True):
            self.assertNotEqual(xa[p]["same_account"], xb[q]["same_account"])
            for k in decoder.VARIANTS["linkage_tgn"]:
                self.assertEqual(xa[p][k], xb[q][k])

    def test_incorrect_weight_rejected(self):
        data = json.loads(gzip.decompress((HERE / "results/ledger.json.gz").read_bytes()))
        fit = data["v1"]["fits"]["42"]
        import csv
        import io

        rows = enumerate(csv.DictReader(io.StringIO(data["v1"]["csv"])))
        val = verify.Sample({i: e for i, e in rows if 115200 <= int(e["timestamp"]) < 147600})
        fit["models"]["structural"]["intercept"] += 0.1
        with self.assertRaisesRegex(ValueError, "gradient"):
            verify.fit_check(fit["models"], val.matrix(fit["validation"]), val.refs)

    def test_portable(self):
        verify.verify(HERE / "results")

    @unittest.skipUnless(os.getenv("ATLAS_DECODER_REPEAT") == "1", "Optional full PyTorch replay")
    def test_repeat(self):
        with tempfile.TemporaryDirectory(dir=HERE) as temp:
            out = Path(temp) / "repeat"
            subprocess.run([sys.executable, "-B", HERE / "replay.py", "--out", out], check=True)
            verify.verify(out)
            for p in (HERE / "results").iterdir():
                self.assertEqual(p.read_bytes(), (out / p.name).read_bytes(), p.name)


if __name__ == "__main__":
    unittest.main()
