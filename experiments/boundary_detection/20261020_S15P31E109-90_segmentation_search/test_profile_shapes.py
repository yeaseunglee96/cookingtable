import unittest
import numpy as np
from profile_shape_model import center_profile


class ShapeTests(unittest.TestCase):
    def test_constant_profile_is_zero(self):
        x=np.tile([1.,2.,3.,4.],(2,17))
        np.testing.assert_array_equal(center_profile(x),np.zeros((2,68)))
        np.testing.assert_array_equal(center_profile(x,True),np.zeros((2,68)))

    def test_time_major_channel_centering(self):
        x=np.ones((1,17,4));x[0,:,0]=np.arange(17)
        result=center_profile(x.reshape(1,68)).reshape(1,17,4)
        np.testing.assert_array_equal(result[0,:,0],np.arange(17)-8)
        np.testing.assert_array_equal(result[0,:,1:],0)

    def test_channel_baseline_invariance(self):
        x=np.random.default_rng(90).random((3,68));offset=np.tile([2.,4.,8.,16.],17)
        np.testing.assert_allclose(center_profile(x),center_profile(x+offset),rtol=0,atol=1e-12)

    def test_unit_positive_scale_invariance(self):
        x=np.random.default_rng(90).random((3,68));a=center_profile(x,True)
        np.testing.assert_allclose(a,center_profile(7*x,True),rtol=0,atol=1e-12)
        np.testing.assert_allclose(np.linalg.norm(a,axis=1),1,rtol=0,atol=1e-12)

    def test_noise_guard(self):
        x=np.full((1,68),.5);x[0,0]+=1e-8
        np.testing.assert_array_equal(center_profile(x,True,1e-6),np.zeros((1,68)))


if __name__=='__main__':unittest.main()
