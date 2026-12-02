import unittest
import numpy as np
from dense_features import tiles_mean
from spatial_search import pool,candidates


class SpatialTests(unittest.TestCase):
    def test_local_change_not_diluted_by_whole_frame_mean(self):
        x=np.zeros((8,8),np.float32);x[:2,:2]=16
        tiles=tiles_mean(x).ravel()[None,:]
        self.assertEqual(pool(tiles,'maximum')[0],16)
        self.assertEqual(pool(tiles,'mean')[0],1)

    def test_peak_time_uses_eight_fps_grid(self):
        x=np.zeros(80);x[25]=1
        np.testing.assert_allclose(candidates(x,10,8,.5,'budget_3',0),[3.125])


if __name__=='__main__':unittest.main()
