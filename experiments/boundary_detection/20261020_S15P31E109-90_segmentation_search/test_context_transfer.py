import unittest
import numpy as np
from context_transfer import context,nearest_squared,exemplar_indices


class ContextTests(unittest.TestCase):
    def test_nearest_distances_agree_with_direct(self):
        rng=np.random.default_rng(7);q=rng.normal(size=(257,5)).astype('float32');e=rng.normal(size=(11,5)).astype('float32')
        np.testing.assert_allclose(nearest_squared(q,e),((q[:,None,:]-e[None,:,:])**2).sum(axis=2).min(axis=1),atol=3e-6)

    def test_constant_scene_has_zero_difference(self):
        np.testing.assert_allclose(context(np.ones((20,4)),1,'difference')[2:-2],0)

    def test_background_is_away_from_reference_boundaries(self):
        times=np.arange(40)/2;p,n=exemplar_indices(times,[5,10,15],1)
        np.testing.assert_array_equal(p,[10,20,30]);self.assertTrue(np.all(np.min(abs(times[n,None]-np.array([5,10,15])[None,:]),axis=1)>2))


if __name__=='__main__':unittest.main()
