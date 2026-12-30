import unittest

import numpy as np
import polars as pl
import torch

from research.atlas_public import score, verify


class FrozenTransferTests(unittest.TestCase):
    def test_ledger_uses_full_group_precision(self):
        y = np.array([1, 1, 0, 0])
        s = np.array([1.0, 0.75, 0.75, 0.75])
        for semantics, n in [("inclusive", 4), ("strict", 1)]:
            row, bits = score.metrics(y, s, dict(threshold=0.75, threshold_semantics=semantics))
            self.assertEqual(row["alerts"], n)
            self.assertAlmostEqual(row["ap"], 0.75)
            for key, value in verify.measures(bits, 4, 2).items():
                self.assertAlmostEqual(row[key], value)

    def test_ledger_rejects_partial_tie(self):
        bits = {
            key: score.bits(np.array(values))
            for key, values in dict(labels=[1, 0], ends=[0, 1], flags=[1, 0]).items()
        }
        with self.assertRaisesRegex(ValueError, "split a tie"):
            verify.measures(bits, 2, 1)

    def test_external_history_has_zero_flow_and_only_earlier_records(self):
        stream = pl.DataFrame(
            dict(
                timestamp=[5, 5, 6],
                source_host=["A", "B", "B"],
                destination_host=["B", "C", "D"],
                authentication_type=["SSH"] * 3,
                logon_type=["Network"] * 3,
                success=[True, False, True],
            )
        )
        vocab = score.net.Vocabulary(("ntlm",), ("network",))

        class Observer(torch.nn.Module):
            def forward(self, x, messages, mask):
                self.current = x
                self.messages = messages
                self.counts = mask.sum((1, 2))
                return torch.zeros(len(x))

        model = Observer()
        score.predict_stream(stream, 0, vocab, {"observer": model})
        self.assertEqual(model.counts.tolist(), [0, 0, 2])
        self.assertEqual(model.current[:, -4:].count_nonzero().item(), 0)
        self.assertEqual(model.messages[..., -6:-2].count_nonzero().item(), 0)
        score.predict_stream(stream.tail(1), 0, vocab, {"observer": model})
        self.assertEqual(model.counts.tolist(), [0])
        with self.assertRaisesRegex(ValueError, "passive fields"):
            score.predict_stream(
                stream.with_columns(label=pl.lit(1)), 0, vocab, {"observer": model}
            )

    def test_all_published_rows(self):
        self.assertEqual(verify.verify(), 24)
