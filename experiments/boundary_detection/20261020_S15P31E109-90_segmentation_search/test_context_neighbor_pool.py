import unittest
import numpy as np
from context_transfer import nearest_squared
from context_neighbor_pool import nearest_k_squared,pooled_ratio,mean_nearest


class NeighborPoolTests(unittest.TestCase):
    def test_blocked_distances_and_single_neighbor_control(self):
        rng=np.random.default_rng(90)
        q=rng.normal(size=(257,8)).astype('float32')
        e=rng.normal(size=(17,8)).astype('float32')
        actual=nearest_k_squared(q,e,7)
        direct=np.sort(((q[:,None]-e[None])**2).sum(axis=-1),axis=1)[:,:7]
        np.testing.assert_allclose(actual,direct,atol=5e-6)
        np.testing.assert_array_equal(actual[:,0],nearest_squared(q,e))

    def test_pooled_neighbors_use_global_order_not_reference_mean(self):
        a=(np.array([[1.,2.,100.]]),np.array([[8.,9.,10.]]))
        b=(np.array([[3.,4.,5.]]),np.array([[6.,7.,8.]]))
        self.assertAlmostEqual(float(pooled_ratio([a,b],3)[0]),7/9)
        np.testing.assert_array_equal(pooled_ratio([a,b],3),pooled_ratio([b,a],3))
        self.assertEqual(float(pooled_ratio([a,b],1)[0]),6/7)

    def test_outlier_and_small_reference_pool(self):
        q=np.array([[0.,0.]],dtype='float32')
        e=np.array([[0.,0.],[2.,0.]],dtype='float32')
        d=nearest_k_squared(q,e,7)
        np.testing.assert_array_equal(d,[[0.,4.]])
        self.assertEqual(float(mean_nearest(d,1)[0]),0)
        self.assertEqual(float(mean_nearest(d,7)[0]),2)


if __name__=='__main__':unittest.main()
