"""Full-environment controls for the actual model inputs used by train.py."""

import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from protocol import PINS, partitions, read
from train import ROOT, TGNScorer, design, np, replay_batches, supervised

from latmove_tgn.datasets.scenario_adapter import ScenarioAdapter, ScenarioSplit
from latmove_tgn.datasets.scenario_pipeline import prepare_scenario_data, scenario_event_ids


def matrix(part):
    return np.vstack([b.features for b in part])


class ModelInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.file = ROOT / "data/scenarios" / PINS["v1"][0] / "authchain.csv"
        rows = read("v1", cls.file.read_bytes())
        cls.parts = partitions(rows, "v1", "withheld", "NTLM")
        cls.batches, cls.meta = design(cls.parts)

    def test_agrees_with_scenario_features(self):
        source = ScenarioAdapter(self.file).events()
        groups = [tuple(source[r.i] for r in part) for part in self.parts]
        data = prepare_scenario_data(ScenarioSplit(*groups), scenario_event_ids(source))
        for clean, archived in zip(
            self.batches, (data.train, data.validation, data.test), strict=True
        ):
            np.testing.assert_array_equal(matrix(clean), matrix(archived))
            self.assertTrue(
                all(not e.source_user and not e.label for b in clean for e in b.events.events)
            )

    def test_attack_metadata_cannot_change_graph_input(self):
        altered = tuple(
            tuple(replace(r, label=1 - r.label, family="other", path="", step=0) for r in part)
            for part in self.parts
        )
        changed, meta = design(altered)
        self.assertEqual(meta, self.meta)
        for old, new in zip(self.batches, changed, strict=True):
            self.assertEqual([b.events for b in old], [b.events for b in new])
        train = supervised(self.batches[0], self.parts[0])
        self.assertEqual(
            [e.label for b in train for e in b.events.events], [r.label for r in self.parts[0]]
        )
        np.testing.assert_array_equal(matrix(train), matrix(self.batches[0]))

    def test_future_truncation_preserves_prefix_scores(self):
        train, validation, test = self.parts
        stop = test[100].time
        trimmed, meta = design((train, validation, [r for r in test if r.time < stop]))
        lengths = [len(p) for p in trimmed]
        self.assertEqual(meta["mean"], self.meta["mean"])
        self.assertEqual(meta["std"], self.meta["std"])
        for old, new in zip(self.batches, trimmed, strict=True):
            np.testing.assert_array_equal(matrix(old[: len(new)]), matrix(new))
        # A short test fit suffices for score-before-observe. Reset between the two probes.
        model = TGNScorer(42, epochs=1)
        model.fit(self.batches[0][:40])
        a = replay_batches(model, trimmed[2])
        model.reset_state()
        b = replay_batches(model, self.batches[2][: lengths[2] + 5])
        np.testing.assert_array_equal(a, b[: len(a)])


if __name__ == "__main__":
    unittest.main()
