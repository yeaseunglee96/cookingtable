import unittest
import numpy as np
from anchored_profile_dtw import anchored_distances, profile_sequences


def exhaustive_distance(a, b, band, anchored=True):
    n = len(a); center = n//2; paths = []

    def visit(i, j, cost, passed):
        cost += float(np.sum((a[i]-b[j])**2))
        passed = passed or (i == center and j == center)
        if i == n-1 and j == n-1:
            if passed or not anchored:
                paths.append(cost)
            return
        for di, dj in [(1, 0), (0, 1), (1, 1)]:
            ni, nj = i+di, j+dj
            if ni < n and nj < n and abs(ni-nj) <= band:
                visit(ni, nj, cost, passed)

    visit(0, 0, 0., False)
    return min(paths)


class AnchoredDTWTests(unittest.TestCase):
    def test_zero_band_matches_flat_l2_and_joint_time_channel_order(self):
        rng = np.random.default_rng(47)
        for width in [68, 136]:
            q = rng.normal(size=(3, width)); r = rng.normal(size=(2, width))
            qs, rs = profile_sequences(q), profile_sequences(r)
            expected = np.sum((q[:, None]-r[None])**2, axis=-1)
            np.testing.assert_allclose(anchored_distances(qs, rs, 0), expected, atol=2e-12, rtol=0)
            np.testing.assert_array_equal(qs[:, :, :4], q[:, :68].reshape(3, 17, 4))
            if width == 136:
                np.testing.assert_array_equal(qs[:, :, 4:], q[:, 68:].reshape(3, 17, 4))

    def test_exhaustive_monotone_paths_match_all_small_pair_costs(self):
        rng = np.random.default_rng(48)
        q = rng.normal(size=(2, 5, 2)); r = rng.normal(size=(3, 5, 2))
        for band in [0, 1, 2]:
            expected = [[exhaustive_distance(a, b, band) for b in r] for a in q]
            np.testing.assert_allclose(anchored_distances(q, r, band), expected, atol=1e-12, rtol=0)

    def test_exact_center_prevents_shifting_event_across_the_boundary(self):
        q = np.array([0., 1., 0., 0., 0.])[:, None]
        r = np.array([0., 0., 1., 0., 0.])[:, None]
        self.assertEqual(exhaustive_distance(q, r, 1, anchored=False), 0.)
        self.assertGreaterEqual(anchored_distances(q[None], r[None], 1)[0, 0], 1.)

    def test_within_side_duration_change_can_align_without_center_movement(self):
        q = np.array([0., 1., 1., 1., 2., 2., 2., 3., 3.])[None, :, None]
        r = np.array([0., 0., 1., 1., 2., 2., 3., 3., 3.])[None, :, None]
        self.assertEqual(anchored_distances(q, r, 0)[0, 0], 2.)
        self.assertEqual(anchored_distances(q, r, 1)[0, 0], 0.)

    def test_symmetry_band_monotonicity_center_bound_and_block_equivalence(self):
        rng = np.random.default_rng(49)
        q = rng.normal(size=(4, 17, 4)); r = rng.normal(size=(3, 17, 4))
        costs = [anchored_distances(q, r, band, block_size=1) for band in [0, 1, 2]]
        self.assertTrue(np.all(costs[2] <= costs[1]+1e-12) and np.all(costs[1] <= costs[0]+1e-12))
        center = np.sum((q[:, None, 8]-r[None, :, 8])**2, axis=-1)
        self.assertTrue(np.all(costs[2] >= center-1e-12))
        np.testing.assert_allclose(costs[2], anchored_distances(r, q, 2).T, atol=1e-12, rtol=0)
        np.testing.assert_array_equal(costs[2], anchored_distances(q, r, 2, block_size=3))
        np.testing.assert_allclose(np.diag(anchored_distances(q, q, 2)), 0., atol=1e-12, rtol=0)

    def test_invalid_shape_band_and_nonfinite_values_rejected(self):
        q = np.zeros((2, 17, 4))
        for band in [-1, .5, True, 9]:
            with self.assertRaises(AssertionError):
                anchored_distances(q, q, band)
        for r in [np.zeros((2, 16, 4)), np.zeros((2, 17, 3)), np.full_like(q, np.nan)]:
            with self.assertRaises(AssertionError):
                anchored_distances(q, r)
        with self.assertRaises(AssertionError):
            profile_sequences(np.zeros((2, 102)))


if __name__ == '__main__':
    unittest.main()
