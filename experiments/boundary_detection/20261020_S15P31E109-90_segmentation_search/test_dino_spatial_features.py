import unittest
import numpy as np
from dino_spatial_features import spatial_pool


class SpatialPoolingTest(unittest.TestCase):
    def test_tiles_preserve_distinct_local_regions(self):
        # Each spatial quadrant has a different orthogonal feature direction.
        tokens=np.zeros((1,16,16,4),np.float32)
        for y in range(16):
            for x in range(16):tokens[0,y,x,2*(y//8)+(x//8)]=1
        tile,mean=spatial_pool(tokens.reshape(1,256,4))
        for y in range(4):
            for x in range(4):
                expected=np.eye(4)[2*(y//2)+(x//2)]
                np.testing.assert_allclose(tile[0,4*y+x],expected)
        np.testing.assert_allclose(mean,np.full((1,4),.5))

    def test_wrong_patch_grid_fails(self):
        with self.assertRaises(AssertionError):spatial_pool(np.ones((1,225,3),np.float32))


if __name__=='__main__':unittest.main()
