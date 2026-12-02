import unittest
import numpy as np
from motion_boundary_features import describe,orientation_hist,feature_views
from independent_motion_boundary_features import independent_describe


class MotionBoundaryFeatureTests(unittest.TestCase):
    def test_zero_and_uniform_camera_translation(self):
        for v in [[0.,0.],[3.,-2.]]:
            flow=np.broadcast_to(v,(8,12,2)).copy()
            np.testing.assert_array_equal(describe(flow),np.zeros((16,25)))

    def test_opposite_horizontal_motion(self):
        flow=np.zeros((8,8,2));flow[:,:4,0]=1;flow[:,4:,0]=-1
        actual=describe(flow);expected=np.zeros((16,8))
        for row in range(4):
            expected[row*4:row*4+2,0]=4;expected[row*4+2:row*4+4,4]=4
        np.testing.assert_allclose(actual[:,:8],expected,atol=1e-14,rtol=0)
        np.testing.assert_array_equal(actual[:,8],np.ones(16))
        np.testing.assert_allclose(actual,independent_describe(flow),atol=1e-12,rtol=0)

    def test_cyclic_half_bin_interpolation(self):
        v=np.asarray([np.cos(-np.pi/8),np.sin(-np.pi/8)])
        histogram=orientation_hist(np.broadcast_to(v,(8,8,2)))
        expected=np.zeros((16,8));expected[:,[0,7]]=.5
        np.testing.assert_allclose(histogram,expected,atol=1e-14,rtol=0)

    def test_affine_motion_boundary_components(self):
        yy,xx=np.mgrid[:12,:16]
        for source,channel,bin_index in [(xx,0,0),(yy,1,2)]:
            flow=np.zeros((12,16,2));flow[:,:,channel]=source
            result=describe(flow);np.testing.assert_allclose(result,independent_describe(flow),atol=1e-12,rtol=0)
            offset=9+8*channel;other=9+8*(1-channel)
            self.assertTrue(np.any(result[:,offset+bin_index]>0))
            np.testing.assert_array_equal(result[:,other:other+8],np.zeros((16,8)))
            values=np.delete(result[:,offset:offset+8],bin_index,axis=1)
            np.testing.assert_allclose(values,0,atol=1e-12,rtol=0)

    def test_nonsquare_random_flow_and_view_layout(self):
        flow=np.random.default_rng(90).normal(size=(12,20,2)).astype(np.float32)
        a=describe(flow);np.testing.assert_allclose(a,independent_describe(flow),atol=1e-12,rtol=0)
        views=feature_views(a[None]);self.assertEqual({k:v.shape for k,v in views.items()},dict(positioned_hof=(1,144),positioned_mbh=(1,256),positioned_joint=(1,400)))
        np.testing.assert_array_equal(views['positioned_joint'].reshape(1,16,25)[:,:,:9].reshape(1,144),views['positioned_hof'])

    def test_invalid_shape_and_nonfinite(self):
        for a in [np.zeros((9,8,2)),np.full((8,8,2),np.nan),np.zeros((8,8,3))]:
            with self.assertRaises(AssertionError):describe(a)


if __name__=='__main__':unittest.main()
