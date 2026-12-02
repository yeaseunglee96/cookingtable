import unittest
import numpy as np
from spatial_context_input import projection_matrix,project_tiles


class SpatialContextInputTests(unittest.TestCase):
    def test_fixed_projection_is_reproducible_and_changes_with_seed(self):
        a=projection_matrix(16*768,8,90);b=projection_matrix(16*768,8,90);c=projection_matrix(16*768,8,91)
        np.testing.assert_array_equal(a,b);self.assertFalse(np.array_equal(a,c))

    def test_tile_scale_invariance_and_frame_unit_norm(self):
        rng=np.random.default_rng(4);tiles=rng.normal(size=(3,16,768)).astype(np.float32);matrix=projection_matrix(16*768,16,90)
        got=project_tiles(tiles,matrix);rescaled=project_tiles(tiles*rng.uniform(.2,8,size=(3,16,1)).astype(np.float32),matrix)
        self.assertEqual(got.shape,(3,16));np.testing.assert_allclose(np.linalg.norm(got,axis=1),1,atol=1e-6)
        np.testing.assert_allclose(got,rescaled,atol=2e-6)


if __name__=='__main__':unittest.main()
