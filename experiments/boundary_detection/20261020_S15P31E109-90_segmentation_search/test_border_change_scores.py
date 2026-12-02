import math
import unittest
import numpy as np
from border_change_scores import change_scores, VIEWS


def scalar(values, fps, window_s, normalization):
    n = len(values);width = round(fps*window_s)
    signed = np.zeros((n, 12))
    for i in range(width, n-width+1):
        if i >= n:
            continue
        for j in range(12):
            a = math.fsum(float(values[k, j]) for k in range(i-width, i))/width
            b = math.fsum(float(values[k, j]) for k in range(i, i+width))/width
            signed[i, j] = b-a
    scales = []
    for j in range(12):
        samples = sorted(abs(signed[i, j]) for i in range(width, min(n-width+1, n)))
        q = 0.
        if normalization == 'q95' and samples:
            position = (len(samples)-1)*.95
            low, high = math.floor(position), math.ceil(position)
            q = samples[low]+(position-low)*(samples[high]-samples[low])
        scales.append(max(.005, q))
    result = {name: [] for name in VIEWS}
    for i in range(n):
        response = [abs(signed[i, j])/(abs(signed[i, j])+scales[j]) for j in range(12)]
        color = math.fsum(response[j] for j in [1, 2, 3, 5, 6, 7])/6
        background = math.fsum(response[j] for j in [9, 10, 11])/3
        for name, value in [('color_border', color), ('background_border', background), ('mixed_border', (color+background)/2)]:
            result[name].append(value)
    return signed, scales, result


class ChangeTests(unittest.TestCase):
    def test_static_and_short_sequences(self):
        for n in [0, 1, 3, 4, 32]:
            result = change_scores(np.full((n, 12), .5), 4, 1, 'q95')
            for values in result['scores'].values():
                np.testing.assert_array_equal(values, np.zeros(n))
            if n < 8:
                self.assertFalse(result['valid'].any())

    def test_step_peak_time_and_edges(self):
        x = np.zeros((32, 12));x[16:] = .5
        result = change_scores(x, 4, 1, 'fixed')
        for score in result['scores'].values():
            self.assertEqual(int(np.argmax(score)), 16)
            self.assertAlmostEqual(score[16], .5/.505)
            self.assertTrue(np.all(score[~result['valid']] == 0))
        self.assertEqual(result['times'][16], 3.875)

    def test_family_isolation_and_area_exclusion(self):
        x = np.zeros((32, 12));x[16:, [0, 4, 8]] = .5
        for values in change_scores(x, 4, 1, 'fixed')['scores'].values():
            self.assertFalse(values.any())
        x[16:, 9:12] = .5
        r = change_scores(x, 4, 1, 'fixed')['scores']
        self.assertFalse(r['color_border'].any())
        np.testing.assert_array_equal(r['mixed_border'], .5*r['background_border'])

    def test_independent_randomized_scalar(self):
        rng = np.random.default_rng(20261020)
        for _ in range(40):
            x = rng.uniform(0, 1, (int(rng.integers(1, 50)), 12))
            for window in [.5, 1, 2]:
                for normalization in ['fixed', 'q95']:
                    result = change_scores(x, 4, window, normalization)
                    signed, scale, scores = scalar(x, 4, window, normalization)
                    np.testing.assert_allclose(result['signed_differences'], signed, atol=1e-13, rtol=0)
                    np.testing.assert_allclose(result['scale'], scale, atol=1e-13, rtol=0)
                    for name in VIEWS:
                        np.testing.assert_allclose(result['scores'][name], scores[name], atol=1e-12, rtol=0)

    def test_level_offset_does_not_create_change(self):
        rng = np.random.default_rng(90);x = rng.uniform(.1, .5, (50, 12))
        for normalization in ['fixed', 'q95']:
            a = change_scores(x, 4, 1, normalization)
            b = change_scores(x+.2, 4, 1, normalization)
            for name in VIEWS:
                np.testing.assert_allclose(a['scores'][name], b['scores'][name], atol=1e-12, rtol=0)

    def test_invalid_inputs(self):
        for x, fps, window, normalization in [
            (np.zeros((3, 11)), 4, 1, 'fixed'),
            (np.full((3, 12), np.nan), 4, 1, 'fixed'),
            (np.full((3, 12), 2), 4, 1, 'fixed'),
            (np.zeros((3, 12)), 0, 1, 'fixed'),
            (np.zeros((3, 12)), 4, .1, 'fixed'),
            (np.zeros((3, 12)), 4, 1, 'unknown')]:
            with self.assertRaises(AssertionError):
                change_scores(x, fps, window, normalization)


if __name__ == '__main__':
    unittest.main()
