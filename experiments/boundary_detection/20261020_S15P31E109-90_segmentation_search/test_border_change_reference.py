import unittest
import numpy as np
from border_change_scores import change_scores
from border_change_reference import reference_changes, scalar_interpolation


class ReferenceTests(unittest.TestCase):
    def test_random_convolution_against_prefix(self):
        rng = np.random.default_rng(5101)
        for _ in range(40):
            x = rng.uniform(0, 1, (int(rng.integers(1, 100)), 12))
            for window in [.5, 1, 2]:
                for mode in ['fixed', 'q95']:
                    a = change_scores(x, 4, window, mode);b = reference_changes(x, 4, window, mode)
                    np.testing.assert_array_equal(a['valid'], b['valid'])
                    np.testing.assert_array_equal(a['times'], b['times'])
                    for key in ['scale', 'signed_differences']:
                        np.testing.assert_allclose(a[key], b[key], atol=1e-12, rtol=0)
                    for name in a['scores']:
                        np.testing.assert_allclose(a['scores'][name], b['scores'][name], atol=1e-10, rtol=0)

    def test_long_static_numerical_residual_and_direction(self):
        x = np.full((10000, 12), .3)
        for window in [.5, 2]:
            a = change_scores(x, 4, window, 'q95');b = reference_changes(x, 4, window, 'q95')
            for name in a['scores']:
                np.testing.assert_allclose(a['scores'][name], b['scores'][name], atol=1e-9, rtol=0)
        x = np.zeros((32, 12));x[16:] = .5
        positive = reference_changes(x, 4, 1, 'fixed')['signed_differences'][16]
        negative = reference_changes(.5-x, 4, 1, 'fixed')['signed_differences'][16]
        np.testing.assert_array_equal(positive, np.full(12, .5))
        np.testing.assert_array_equal(negative, np.full(12, -.5))

    def test_scalar_interpolation_irregular_knots_and_edges(self):
        rng = np.random.default_rng(5102)
        for _ in range(40):
            x = np.cumsum(rng.uniform(.01, 1, 100))-.125
            y = rng.uniform(0, 1, 100)
            q = np.r_[x, x[0]-1, x[-1]+1, rng.uniform(x[0], x[-1], 100)]
            np.testing.assert_allclose(scalar_interpolation(x, y, q), np.interp(q, x, y), atol=1e-14, rtol=0)


if __name__ == '__main__':
    unittest.main()
