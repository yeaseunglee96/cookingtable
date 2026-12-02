import unittest
import numpy as np
from local_tile_features import pool_regions,local_costs


class LocalTileTests(unittest.TestCase):
    def test_uniform_scene_change_has_zero_center_contrast(self):
        np.testing.assert_allclose(pool_regions(np.full((1,16),.3)),[[.3,.3,0]],atol=1e-15)

    def test_peripheral_change_retained_only_by_top_pool(self):
        cost=np.zeros((1,16));cost[0,[0,1,2,3]]=1
        np.testing.assert_array_equal(pool_regions(cost),[[0,1,0]])

    def test_center_change_has_positive_center_contrast(self):
        cost=np.zeros((1,16));cost[0,[5,6,9,10]]=1
        np.testing.assert_array_equal(pool_regions(cost),[[1,1,1]])

    def test_single_center_tile_not_diluted_over16(self):
        cost=np.zeros((1,16));cost[0,5]=1
        np.testing.assert_array_equal(pool_regions(cost),[[.25,.25,.25]])
        self.assertEqual(cost.mean(),.0625)

    def test_one_tile_transition_and_full_window_mask(self):
        x=np.zeros((8,16,2));x[:,:,0]=1;x[4:,5]=[0,1]
        cost,valid=local_costs(x,1,0)
        self.assertEqual(np.flatnonzero(valid).tolist(),list(range(2,7)))
        self.assertEqual(cost[4,5],1);np.testing.assert_array_equal(np.delete(cost[4],5),0)
        np.testing.assert_array_equal(cost[~valid],0)


if __name__=='__main__':unittest.main()
