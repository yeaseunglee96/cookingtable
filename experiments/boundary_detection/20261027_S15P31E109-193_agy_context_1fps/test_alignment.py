"""Model-free timestamp alignment invariants, including VFR/nonzero PTS origin."""
import unittest
from prepare import align_1fps


class Alignment(unittest.TestCase):
    def test_vfr_targets_and_original_pts_are_distinct(self):
        original = [10, 10.4, 11.07, 11.73, 12.12, 12.9, 13.4]
        targets, indexes, relative = align_1fps(original, 3.6)
        self.assertEqual(targets, [0, 1, 2, 3])
        self.assertEqual(indexes, [0, 2, 4, 6])
        self.assertEqual([original[i] for i in indexes], [10, 11.07, 12.12, 13.4])
        self.assertAlmostEqual(relative[indexes[1]], 1.07)

    def test_missing_tail_or_duplicate_pts_are_not_invented(self):
        for pts, duration in [([0, .5], 2), ([0, 1, 1, 2], 2), ([0, float('nan')], 1), ([0, 3.1], 4)]:
            with self.assertRaises(ValueError):
                align_1fps(pts, duration)


if __name__ == '__main__':
    unittest.main()
