import unittest
import numpy as np
from motion_tile_features import pool_tiles


class MotionTileFeaturesTests(unittest.TestCase):
    def test_static_video_uses_uniform_fallback(self):
        tiles=np.broadcast_to(np.eye(4)[None,:,:],(8,4,4)).copy()
        result=pool_tiles(tiles)
        self.assertTrue(result['video_uniform_fallback'])
        self.assertEqual(result['motion_uniform_fallback_frames'],8)
        for name in ['tile_variance','tile_motion']:
            np.testing.assert_array_equal(result[name],result['tile_uniform'])

    def test_only_moving_tile_receives_activity_weight(self):
        tiles=np.broadcast_to(np.array([1.,0.,0.]),(8,4,3)).copy()
        angles=np.arange(8)*.12
        tiles[:,2]=np.c_[np.cos(angles),np.sin(angles),np.zeros(8)]
        result=pool_tiles(tiles)
        np.testing.assert_allclose(result['video_weights'],[0,0,1,0],atol=1e-7)
        np.testing.assert_allclose(result['motion_weights'],np.tile([0,0,1,0],(8,1)),atol=1e-7)
        np.testing.assert_allclose(result['tile_motion'],tiles[:,2],atol=1e-7)

    def test_variance_pool_is_independent_of_frame_order(self):
        tiles=np.random.default_rng(90).normal(size=(12,4,8))
        order=np.random.default_rng(91).permutation(12)
        a=pool_tiles(tiles);b=pool_tiles(tiles[order])
        np.testing.assert_allclose(b['tile_variance'],a['tile_variance'][order],atol=1e-7)
        np.testing.assert_allclose(b['video_weights'],a['video_weights'],atol=1e-7)

    def test_uniform_pool_renormalizes_each_input_tile(self):
        tiles=np.array([[[2.,0.],[0.,3.]]])
        result=pool_tiles(tiles)
        np.testing.assert_allclose(result['tile_uniform'],[[2**-.5,2**-.5]],atol=1e-7)
        for name in ['tile_uniform','tile_motion','tile_variance']:
            self.assertTrue(np.isfinite(result[name]).all())


if __name__=='__main__':
    unittest.main()
