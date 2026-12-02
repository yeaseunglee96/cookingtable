import unittest
import numpy as np
from paired_reference_pool import paired_reference_scores, METHODS


def bank(p, n):
    return np.array(p, dtype=float).reshape(-1, 1), np.array(n, dtype=float).reshape(-1, 1)


class PairedReferenceTests(unittest.TestCase):
    def test_nearest_source_pairing_differs_from_unrelated_global_minima(self):
        pairs = [bank([1], [100]), bank([100], [1]), bank([.2], [.8])]
        got = paired_reference_scores(pairs, ['a', 'b', 'c'], ['a', 'b', 'c'])
        self.assertAlmostEqual(got['paired1']['native'][0], .8)
        self.assertAlmostEqual(got['paired3']['native'][0], (100/101+1/101+.8)/3)
        # Historical global min ratio would use p=.2 and n=.8 here,and agrees
        # accidentally;two antagonistic references below expose cross-source mixing.
        two = paired_reference_scores(pairs[:2], ['a', 'b'], ['a', 'b'])
        self.assertAlmostEqual(two['paired1']['native'][0], 100/101)
        self.assertNotAlmostEqual(two['paired1']['native'][0], .5)

    def test_source_groups_have_equal_weight_and_median_is_explicit(self):
        pairs = [bank([0], [1]), bank([0], [1]), bank([1], [0]), bank([.5], [.5])]
        got = paired_reference_scores(pairs, ['a', 'b', 'c', 'd'], ['x', 'x', 'y', 'z'])
        self.assertAlmostEqual(got['groupmean']['native'][0], .5)
        self.assertAlmostEqual(got['groupmedian']['native'][0], .5)
        self.assertNotAlmostEqual(got['groupmean']['native'][0], (1+1+0+.5)/4)
        two = paired_reference_scores(pairs[:3], ['a', 'b', 'c'], ['x', 'x', 'y'])
        self.assertAlmostEqual(two['groupmean']['native'][0], .5)
        asymmetric = paired_reference_scores([bank([1], [0]), bank([.75], [.25]), bank([0], [1])],
                                             ['a', 'b', 'c'], ['x', 'y', 'z'])
        self.assertAlmostEqual(asymmetric['groupmean']['native'][0], 1.25/3)
        self.assertAlmostEqual(asymmetric['groupmedian']['native'][0], .25)

    def test_each_frame_has_own_locality_and_ties_are_id_stable(self):
        pairs = [bank([0, 9], [1, 1]), bank([1, 0], [9, 1])]
        a = paired_reference_scores(pairs, ['b', 'a'], ['x', 'y'])
        b = paired_reference_scores(pairs[::-1], ['a', 'b'], ['y', 'x'])
        np.testing.assert_array_equal(a['paired1']['native'], [1, 1])
        for name in METHODS: np.testing.assert_array_equal(a[name]['native'], b[name]['native'])
        tie = paired_reference_scores([bank([1], [3]), bank([3], [1])], ['z', 'a'], ['x', 'y'])
        self.assertAlmostEqual(tie['paired1']['native'][0], .25)

    def test_nearest_three_inside_reference_and_neutral_fallback(self):
        pairs = [(np.array([[10, 1, 2, 3], [0, 0, 0, 0]], float), np.array([[8, 4, 6, 100], [0, 0, 0, 0]], float))]
        got = paired_reference_scores(pairs, ['a'], ['g'])
        for name in METHODS:
            np.testing.assert_array_equal(got[name]['native'], [.75, .5])
            self.assertEqual(got[name]['neutral_frames'], 1)

    def test_invalid_shapes_nonfinite_negative_and_duplicate_identity_rejected(self):
        for pairs, ids, groups in [([], [], []), ([bank([1], [2])]*2, ['a', 'a'], ['x', 'x']),
            ([bank([-1], [2])], ['a'], ['x']), ([bank([np.nan], [2])], ['a'], ['x']),
            ([(np.zeros((2, 1)), np.zeros((1, 1)))], ['a'], ['x'])]:
            with self.assertRaises(AssertionError): paired_reference_scores(pairs, ids, groups)


if __name__ == '__main__': unittest.main()
