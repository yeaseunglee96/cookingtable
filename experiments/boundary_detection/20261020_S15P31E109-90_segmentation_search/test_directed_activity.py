import unittest
import numpy as np
from directed_activity_features import directed_channels,profiles
from activity_profile_features import temporal_profiles


class DirectedTests(unittest.TestCase):
    def test_opposing_motion_not_cancelled(self):
        flow=np.zeros((2,16,7));flow[:,0:4,1]=3;flow[:,4:8,1]=-2
        out=directed_channels(flow)
        np.testing.assert_array_equal(out[:,2],[3,3]);np.testing.assert_array_equal(out[:,3],[2,2]);self.assertTrue(np.all(out[:,4:]==0))

    def test_radial_channels_independent_of_axis_sign(self):
        flow=np.zeros((1,16,7));flow[:,:,3]=2;flow[:,:,4]=1;flow[:,:,2]=-4
        np.testing.assert_array_equal(directed_channels(flow),[[2,1,0,0,0,4]])

    def test_legacy_profile_exact(self):
        times=np.arange(80)/4;x=np.random.default_rng(90).random((80,4)).astype(np.float32)
        for window in [2,4]:np.testing.assert_array_equal(profiles(times,x,window),temporal_profiles(times,x,window))


if __name__=='__main__':unittest.main()
