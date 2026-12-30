"""Portable tamper and numerical boundary tests."""

import base64
import gzip
import json
import unittest

from verify import HERE, KEY, cutoff, draws, initial, report


class Arithmetic(unittest.TestCase):
    def test_draw(self):
        # First MT19937 word for the standard seed, restricted to the low 24 bits.
        self.assertEqual(next(draws(5489)), (3499211612 & 0xFFFFFF) / 2**24)

    def test_rounding_differs_in_the_first_column_entry(self):
        params = initial(42)
        self.assertEqual(params["split"][KEY][8], 0.26579517126083374)
        self.assertEqual(params["once"][KEY][8], 0.26579520106315613)

    def test_strict_boundary(self):
        rule = dict(
            validation_event_count=40,
            threshold=0.7,
            threshold_semantics="strict",
            achieved_alert_count=1,
            target_alert_count=2,
        )
        self.assertEqual(sum(cutoff([0.8, 0.7, 0.7] + [0.2] * 37, rule)), 1)

    def test_changed_parameter_rejected(self):
        data = json.loads(gzip.decompress((HERE / "results/evidence.json.gz").read_bytes()))
        layer = data["frozen"][0]["parameters"]
        values = bytearray(base64.b64decode(layer[KEY]))
        values[8 * 4] ^= 1
        layer[KEY] = base64.b64encode(values).decode()
        with self.assertRaisesRegex(ValueError, "Weights"):
            report(data)

    def test_changed_cutoff_rejected(self):
        data = json.loads(gzip.decompress((HERE / "results/evidence.json.gz").read_bytes()))
        data["frozen"][0]["cut"]["threshold"] = 0.0
        with self.assertRaisesRegex(ValueError, "Threshold"):
            report(data)


if __name__ == "__main__":
    unittest.main()
