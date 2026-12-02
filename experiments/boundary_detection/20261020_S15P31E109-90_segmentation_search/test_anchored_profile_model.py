import unittest
from types import SimpleNamespace
import numpy as np
from anchored_profile_model import AnchoredProfiles, nearest_aligned
from anchored_profile_dtw import profile_sequences
from verify_anchored_curves import full_grid_distances, independent_sequence
from test_anchored_profile_dtw import exhaustive_distance


class AnchoredIntegrationTests(unittest.TestCase):
    def test_independent_graph_matches_exhaustive_center_forced_paths(self):
        rng = np.random.default_rng(53)
        q = rng.normal(size=(5, 2)); refs = rng.normal(size=(3, 5, 2))
        for band in [0, 1, 2]:
            expected = [exhaustive_distance(q, ref, band) for ref in refs]
            np.testing.assert_allclose(full_grid_distances(q, refs, band), expected, atol=1e-12, rtol=0)
        values = rng.normal(size=(3, 136))
        np.testing.assert_array_equal(independent_sequence(values), profile_sequences(values))

    def model(self):
        obj = AnchoredProfiles.__new__(AnchoredProfiles)
        obj.bands = {'diag2': 0, 'warp1': 1, 'warp2': 2}
        rng = np.random.default_rng(51)
        obj.sequences = {('q', 2): rng.normal(size=(9, 17, 8)), ('r', 2): rng.normal(size=(10, 17, 8))}
        obj.banks = {(f, 'r', 2, mode): dict(positive_indices=[1, 3], background_indices=[4+f, 7])
                     for f in [0, 1] for mode in ['uniform', 'proposals']}
        # Uniform indices are fold invariant,as required by the actual banks.
        obj.banks[1, 'r', 2, 'uniform'] = obj.banks[0, 'r', 2, 'uniform']
        obj.positive = {}; obj.negative = {}; obj.curves = {}
        obj.times = {'q': np.arange(9)/4}
        obj.references = {(0, 'q'): ['r']}
        obj.archive = SimpleNamespace(anchors={(0, 'q'): np.array([.125, .75, 1.625])})
        return obj

    def test_diagonal_nearest_preserves_joint_flat_l2_order(self):
        rng = np.random.default_rng(52)
        q, r = rng.normal(size=(5, 136)), rng.normal(size=(7, 136))
        direct = np.sort(np.sum((q[:, None]-r[None])**2, axis=-1), axis=1)[:, :3]
        np.testing.assert_allclose(nearest_aligned(profile_sequences(q), profile_sequences(r), 0), direct, atol=2e-12, rtol=0)

    def test_queries_subsample_but_reference_indices_do_not(self):
        obj = self.model()
        p, n = obj.pair('q', 'r', 0, 'diag2', 2, 'uniform')
        q, r = obj.sequences['q', 2][::2], obj.sequences['r', 2]
        for got, indices in [(p, [1, 3]), (n, [4, 7])]:
            want = np.sort(np.sum((q[:, None]-r[None, indices])**2, axis=(2, 3)), axis=1)
            np.testing.assert_allclose(got, want, atol=2e-12, rtol=0)
        obj.pair('q', 'r', 0, 'diag2', 2, 'proposals')
        obj.pair('q', 'r', 1, 'diag2', 2, 'proposals')
        self.assertEqual(len(obj.positive), 1)
        self.assertEqual(len(obj.negative), 3)
        self.assertFalse(np.array_equal(obj.negative['q', 'r', 'diag2', 2, 'proposals', 0], obj.negative['q', 'r', 'diag2', 2, 'proposals', 1]))

    def test_candidate_interpolation_uses_two_fps_grid(self):
        obj = self.model()
        row = obj.query(0, 'q', 'warp1', 2, 'uniform')
        self.assertEqual(len(row['native']), 5)
        want = np.interp(obj.archive.anchors[0, 'q'], np.arange(5)/2, row['native'])
        np.testing.assert_array_equal(row['candidate'], want)
        self.assertIs(row, obj.query(0, 'q', 'warp1', 2, 'uniform'))


if __name__ == '__main__':
    unittest.main()
