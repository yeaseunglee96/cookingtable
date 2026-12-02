import math
import random
import unittest
import numpy as np
from scipy.ndimage import binary_opening, binary_closing
from border_occupancy import border_components, geometry, morphology, mask_families, describe


from border_occupancy_reference import independent_components, independent_features


class BorderOccupancyTests(unittest.TestCase):
    def test_border_region_and_isolated_interior(self):
        mask = np.zeros((20, 20), bool)
        mask[0:3, 4:8] = True
        mask[10:14, 10:14] = True
        chosen = border_components(mask)
        self.assertEqual(int(chosen.sum()), 12)
        self.assertFalse(chosen[11, 11])

    def test_diagonal_connectivity_and_tiny_region_rejection(self):
        mask = np.eye(12, dtype=bool)
        np.testing.assert_array_equal(border_components(mask, minimum_area_fraction=.08), mask)
        self.assertFalse(border_components(mask, minimum_area_fraction=.1).any())
        self.assertFalse(border_components(np.zeros((12, 12), bool)).any())

    def test_40_random_masks_against_scalar_components(self):
        rng = random.Random(5190)
        for _ in range(40):
            h, w = rng.randrange(8, 24), rng.randrange(8, 24)
            mask = np.array([[rng.random() < .32 for x in range(w)] for y in range(h)])
            np.testing.assert_array_equal(border_components(mask, .15, .02), independent_components(mask, .15, .02))

    def test_morphology_matches_independent_library_with_zero_padding(self):
        mask = np.zeros((20, 20), bool)
        mask[:12, 3:10] = True
        mask[4, 6] = False
        mask[18, 18] = True
        expected = binary_closing(binary_opening(mask, structure=np.ones((3, 3))), structure=np.ones((3, 3)))
        np.testing.assert_array_equal(morphology(mask), expected)

    def test_full_and_empty_geometry(self):
        mask = np.ones((10, 12), bool)
        actual = geometry(mask, mask)
        depth = sum(min(x, 11-x, y, 9-y)/5 for y in range(10) for x in range(12))/120
        np.testing.assert_allclose(actual, [1., 1., 1., depth], rtol=0, atol=1e-15)
        np.testing.assert_array_equal(geometry(~mask, ~mask), np.zeros(4))

    def test_sequential_background_and_static_frames(self):
        frame = np.zeros((20, 20, 3), np.uint8)
        values, background = describe(frame, None)
        np.testing.assert_array_equal(values, np.zeros(12))
        values, following = describe(frame, background)
        np.testing.assert_array_equal(values, np.zeros(12))
        np.testing.assert_array_equal(following, background)
        changed = frame.copy();changed[:, :6] = 255
        masks, following = mask_families(changed, background)
        self.assertEqual(int(masks[2].sum()), 120)
        alpha = 1-math.exp(-1/64)
        np.testing.assert_allclose(following[:, :6], alpha*255, rtol=0, atol=1e-14)
        described, _ = describe(changed, background)
        self.assertGreater(described[8], 0)
        self.assertGreater(described[9], 0)

    def test_full_mask_pipeline_against_reference_primitives(self):
        frame = np.zeros((32, 48, 3), np.uint8)
        frame[:20, 5:22] = [60, 100, 180]
        frame[12:20, 32:40] = [60, 100, 180]
        actual, _ = describe(frame, np.zeros((32, 48), np.float64))
        # For zero old background,all nonblack pixels here exceed gray20.
        foreground = np.any(frame != 0, axis=-1)
        expected = independent_features(frame, foreground)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-7)


if __name__ == '__main__':
    unittest.main()
