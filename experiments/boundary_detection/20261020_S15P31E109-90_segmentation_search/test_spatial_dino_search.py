import unittest
import numpy as np
from spatial_dino_search import window_change,tile_aggregates,hysteresis


class SpatialChangeTest(unittest.TestCase):
    def test_one_local_change_survives_global_median(self):
        x=np.zeros((20,16,2));x[:,:,0]=1;x[10:,5,0]=0;x[10:,5,1]=1
        changed=window_change(x,1)
        scores=tile_aggregates(changed)
        self.assertAlmostEqual(scores['max'][10],1)
        self.assertAlmostEqual(scores['median'][10],0)
        self.assertAlmostEqual(scores['center_max'][10],1)
        self.assertAlmostEqual(scores['foreground_max'][10],1)
        self.assertAlmostEqual(scores['top3'][10],1/3)

    def test_static_nonzero_features_have_no_changes(self):
        x=np.tile(np.array([.6,.8]),(20,16,1))
        np.testing.assert_allclose(window_change(x,1),0,atol=1e-12)
        self.assertEqual(len(hysteresis(np.ones(20),.5,.9,0,'end')),0)

    def test_hysteresis_endpoint_and_gap(self):
        score=np.array([0,0,0,1,3,1,0,2,1,0,0,0,0,0,0,0,0,0,0,0],float)
        np.testing.assert_array_equal(hysteresis(score,.5,.9,0,'start'),[1.5,3.5])
        np.testing.assert_array_equal(hysteresis(score,.5,.9,0,'end'),[3,4.5])
        np.testing.assert_array_equal(hysteresis(score,.5,.9,.5,'end'),[4.5])


if __name__=='__main__':unittest.main()
