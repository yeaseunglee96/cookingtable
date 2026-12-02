from collections import Counter
import itertools
import json
from pathlib import Path
import unittest
import numpy as np
from border_change_model import configurations, condition, mixture


class AdapterPreparationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(Path(__file__).with_name('config_border_change.json').read_text(encoding='utf-8'))

    def test_equal_grids_and_controls(self):
        configs = configurations(self.cfg)
        self.assertEqual(len(configs), 2066)
        counts = Counter(condition(s) for s in configs.values())
        self.assertEqual(counts.pop('frozen_joint75'), 2)
        self.assertEqual(counts.pop('regrid_joint75'), 48)
        self.assertEqual(set(counts.values()), {336})
        self.assertEqual(len(counts), 6)

    def test_cartesian_factor_sets_and_pure_deduplication(self):
        configs = configurations(self.cfg)
        fields = ['view', 'normalization', 'border_window_s', 'base_objective', 'border_weight', 'score_floor', 'spacing_s', 'cap_per_min']
        actual = {tuple(s[k] for k in fields) for s in configs.values() if s['family'] == 'border_change'}
        expected = set()
        for factors in itertools.product(['color_border', 'background_border', 'mixed_border'], ['fixed', 'q95'], [.5, 2], [.35, .45, .5, .55], [.5, 1, 2], [None, 6]):
            view, norm, window, floor, spacing, cap = factors
            expected.add((view, norm, window, None, 1., floor, spacing, cap))
            for base, weight in itertools.product(['boundary_f1', 'interval_iou'], [.25, .5, .75]):
                expected.add((view, norm, window, base, weight, floor, spacing, cap))
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 2016)

    def test_convex_scores_scalar_and_endpoints(self):
        rng = np.random.default_rng(51);a = rng.random(100);b = rng.random(100)
        for w in [0, .25, .5, .75, 1]:
            expected = np.array([(1-w)*float(x)+w*float(y) for x, y in zip(a, b)])
            np.testing.assert_array_equal(mixture(a, b, w), expected)
        np.testing.assert_array_equal(mixture(None, b, 1), b)
        self.assertFalse(np.shares_memory(mixture(None, b, 1), b))

    def test_score_contract_rejects_invalid_input(self):
        for a, b, w in [(None, [1], .5), ([1], [1, 2], .5), ([np.nan], [0], .5), ([0], [2], .5), ([0], [0], 2)]:
            with self.assertRaises(AssertionError):
                mixture(a, b, w)


if __name__ == '__main__':
    unittest.main()
