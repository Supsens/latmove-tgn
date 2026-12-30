"""Synthetic checks for the GUIDE arm fitting and score isolation contract."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


class ArmTests(unittest.TestCase):
    def test_test_features_do_not_change_any_fit_or_other_held_out_scores(self):
        from research.guide_org_v1.models import fit_predict

        rng = np.random.default_rng(11)
        x = rng.normal(size=(48, 3)).astype(np.float32)
        h = rng.normal(size=(48, 2, 3)).astype(np.float32)
        mask = rng.random((48, 2)) > 0.2
        train = np.arange(32)
        val = np.arange(32, 40)
        test = np.array([47, 40, 44, 41, 46, 42, 45, 43])
        y_train = (x[train, 0] > 0).astype(np.uint8)
        y_val = (x[val, 0] > 0).astype(np.uint8)
        original_x, original_h, original_mask = x.copy(), h.copy(), mask.copy()
        with TemporaryDirectory() as root:
            first, fit_one = fit_predict(
                x, h, mask, train, val, test, y_train, y_val, out_dir=Path(root) / 'first',
            )
            x2, h2, mask2 = x.copy(), h.copy(), mask.copy()
            x2[test[1]] += 500.0
            h2[test[1]] -= 800.0
            mask2[test[1]] = ~mask2[test[1]]
            second, fit_two = fit_predict(
                x2, h2, mask2, train, val, test[::-1], y_train, y_val,
                out_dir=Path(root) / 'second',
            )
            self.assertEqual(set(first), {
                'logistic', 'static_xgb', 'history_xgb', 'static_mlp', 'temporal_gnn',
            })
            self.assertEqual(fit_one, fit_two)
            json.dumps(fit_one, allow_nan=False)
            self.assertEqual(fit_one['arms']['static_mlp']['parameters'],
                             fit_one['arms']['temporal_gnn']['parameters'])
            for arm, scores in first.items():
                with self.subTest(arm=arm):
                    self.assertEqual(scores.shape, (test.size,))
                    self.assertTrue(np.isfinite(scores).all())
                    self.assertTrue(((scores >= 0) & (scores <= 1)).all())
                    np.testing.assert_array_equal(
                        np.delete(scores, 1), np.delete(second[arm][::-1], 1),
                    )
                    metadata = fit_one['arms'][arm]
                    self.assertEqual(len(metadata['fit_sha256']), 64)
                    self.assertTrue((Path(root) / 'first' / metadata['model_file']).is_file())
        np.testing.assert_array_equal(x, original_x)
        np.testing.assert_array_equal(h, original_h)
        np.testing.assert_array_equal(mask, original_mask)

    def test_rejects_validation_or_test_rows_in_training(self):
        from research.guide_org_v1.models import fit_predict

        with TemporaryDirectory() as root:
            for validation, test in (([0, 2], [3]), ([2], [1, 3])):
                with (
                    self.subTest(validation=validation, test=test),
                    self.assertRaisesRegex(ValueError, 'disjoint'),
                ):
                    fit_predict(
                        np.zeros((4, 1), dtype=np.float32),
                        np.zeros((4, 2, 1), dtype=np.float32),
                        np.zeros((4, 2), dtype=bool),
                        np.array([0, 1]), np.array(validation), np.array(test),
                        np.array([0, 1], dtype=np.uint8),
                        np.ones(len(validation), dtype=np.uint8), out_dir=Path(root),
                    )
