import unittest
import numpy as np
from context_transfer import context
from proposal_context import select_weighted_candidates
from relative_context import describe, select_positive_candidates


class RelativeContextTests(unittest.TestCase):
    def test_original_descriptor_is_exact_control(self):
        x = np.random.default_rng(90).normal(size=(40, 8)).astype(np.float32)
        for window in [1, 2]:
            np.testing.assert_array_equal(describe(x, window, 'transition'), context(x, window, 'transition'))

    def test_centered_descriptor_removes_constant_background(self):
        rng = np.random.default_rng(90)
        x = rng.normal(size=(40, 8))
        for mode in ['unit_difference', 'centered_transition']:
            np.testing.assert_allclose(describe(x, 2, mode), describe(x+rng.normal(size=8), 2, mode), atol=2e-6)
            np.testing.assert_array_equal(describe(np.full((40, 8), 3.25), 2, mode), 0)

    def test_unit_differences_preserve_direction_not_amplitude(self):
        x = np.random.default_rng(91).normal(size=(40, 8))
        actual = describe(x, 1, 'unit_difference')
        np.testing.assert_allclose(actual, describe(x*7, 1, 'unit_difference'), atol=2e-6)
        np.testing.assert_allclose(actual[1:], -describe(-x, 1, 'unit_difference')[1:], atol=2e-6)
        np.testing.assert_allclose(np.linalg.norm(actual[1:], axis=1), 1, atol=2e-6)
        self.assertTrue(np.isfinite(actual).all())

    def test_positive_pruning_preserves_exact_selected_times(self):
        rng = np.random.default_rng(92)
        for _ in range(100):
            times = np.sort(rng.choice(np.arange(1, 100)*.25, size=24, replace=False))
            scores = rng.choice([.3, .45, .5, .55, .7], size=24)
            for floor in [.35, .45, .5, .55]:
                for cap in [None, 0, 1, 3, 30]:
                    for spacing in [.5, 1, 2]:
                        np.testing.assert_array_equal(select_positive_candidates(times, scores, spacing, floor, cap),
                            select_weighted_candidates(times, scores, spacing, floor, cap))


if __name__ == '__main__':
    unittest.main()
