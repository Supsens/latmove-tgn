from importlib import import_module, util
import unittest

import polars as pl


class ReplayContract(unittest.TestCase):
    def replay(self):
        self.assertIsNotNone(util.find_spec("run_replay"), "the replay implementation is not present")
        return import_module("run_replay")

    def test_panel_restores_order_keeps_all_positives_and_does_not_repeat_unmatched(self):
        replay = self.replay()
        self.assertEqual(replay.panel_indices([0, 1, 0, 0, 1, 0, 0, 0], 3, 42).tolist(), [0, 1, 4, 5, 7])

    def test_request_ignores_annotation_identity_timestamp_and_flow_values(self):
        replay = self.replay()
        row = {f"feature_{name}": float(i) for i, name in enumerate(replay.AUTH_FEATURES)}
        row.update(label=1, event_id=987, timestamp=654, source_user="n/a", feature_flow_count_60s=999)
        request = replay.request_from_row(row)
        self.assertEqual(list(request), ["state", "questions"])
        self.assertEqual(list(request["state"]), list(replay.AUTH_FEATURES))
        self.assertEqual(list(request["state"].values()), [float(i) for i in range(11)])
        self.assertEqual(request["questions"], {"published_annotation": {"type": "noul", "instructions": "Does this authentication context resemble the published LANL red-team annotations?"}})

    def test_alert_filter_is_inclusive_and_independent_of_labels(self):
        replay = self.replay()
        f = pl.DataFrame({"event_id": [7, 8, 9], "timestamp": [10, 11, 11], "score": [0.49, 0.5, 0.51], "label": [1, 0, 1]})
        self.assertEqual(replay.queue_indices(f["score"].to_numpy(), 0.5).tolist(), [1, 2])


if __name__ == "__main__":
    unittest.main()
