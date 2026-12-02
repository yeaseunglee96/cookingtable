import unittest
import numpy as np
from activity_profile_features import normalize_activity,activity_channels,temporal_profiles


class ActivityProfileTests(unittest.TestCase):
    def test_zero_and_constant_levels(self):
        raw=np.zeros((100,4));raw[:,1]=.25
        result,record=normalize_activity(raw)
        np.testing.assert_array_equal(result[:,0],0);np.testing.assert_array_equal(result[:,1],1)
        self.assertEqual(record['zero_channels'],[True,False,True,True])

    def test_rare_burst_is_not_erased_by_zero_quantile(self):
        raw=np.zeros((1000,4));raw[-1,2]=12
        result,record=normalize_activity(raw)
        self.assertEqual(record['q95'][2],0);self.assertTrue(record['relative_scale_floor_used'][2])
        self.assertEqual(result[-1,2],1);self.assertEqual(result[:-1,2].sum(),0)

    def test_top4_pools_and_interpolated_classic_samples(self):
        flow=np.zeros((5,16,7));flow[:,:,0]=np.arange(16);flow[:,:,5]=np.arange(16)/16
        result,record=activity_channels(np.arange(5)/4,flow,np.arange(3)/2,np.array([0.,1.,0.]),np.array([0.,2.,4.]))
        self.assertAlmostEqual(record['maximum'][0],13.5);self.assertAlmostEqual(record['maximum'][1],13.5/16)
        self.assertAlmostEqual(record['scale'][2],3.8)
        np.testing.assert_allclose(result[:,2],[0,1/3.8,2/3.8,3/3.8,1],atol=1e-7)
        self.assertEqual(result[0,3],0);self.assertGreater(result[2,3],result[1,3])

    def test_profiles_preserve_order_and_clamp_edges(self):
        times=np.arange(41)/4;activity=np.tile((times/10)[:,None],(1,4))
        result=temporal_profiles(times,activity,2).reshape(41,17,4)
        np.testing.assert_allclose(result[20,:,0],(5+np.linspace(-2,2,17))/10,atol=1e-7)
        np.testing.assert_array_equal(result[0,:9],0)
        np.testing.assert_array_equal(result[-1,8:],1)

    def test_onset_and_offset_profiles_differ(self):
        times=np.arange(41)/4;activity=np.zeros((41,4));activity[times>=5]=1
        up=temporal_profiles(times,activity,2);down=temporal_profiles(times,1-activity,2)
        self.assertFalse(np.array_equal(up[20],down[20]))
        self.assertLess(up[20,:4].mean(),up[20,-4:].mean())

    def test_profiles_do_not_unit_normalize_away_level(self):
        times=np.arange(41)/4
        half=temporal_profiles(times,np.full((41,4),.5),4)
        full=temporal_profiles(times,np.ones((41,4)),4)
        np.testing.assert_array_equal(full,half*2)


if __name__=='__main__':unittest.main()
