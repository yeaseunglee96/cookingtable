import unittest
import numpy as np
from local_mmd import kernel_matrix,sliding_mmd_squared


class LocalMMDTests(unittest.TestCase):
    def test_prefix_sums_match_direct_kernel_blocks(self):
        x=np.random.default_rng(90).normal(size=(24,7))
        for kernel in ['linear','rbf']:
            k,_=kernel_matrix(x,kernel)
            for w in [1,2,5]:
                actual=sliding_mmd_squared(k,w)
                for c in range(w,len(x)-w+1):
                    direct=k[c-w:c,c-w:c].mean()+k[c:c+w,c:c+w].mean()-2*k[c-w:c,c:c+w].mean()
                    self.assertAlmostEqual(actual[c],max(0,direct),places=11)

    def test_variance_change_can_differ_despite_equal_means(self):
        x=np.array([[-1.],[1.],[-2.],[2.]])
        linear,_=kernel_matrix(x,'linear')
        rbf,scale=kernel_matrix(x,'rbf')
        self.assertEqual(sliding_mmd_squared(linear,2)[2],0)
        self.assertGreater(sliding_mmd_squared(rbf,2)[2],.01)
        self.assertGreater(scale,0)

    def test_constant_video_no_boundary_and_known_step(self):
        k,_=kernel_matrix(np.ones((20,3)),'rbf')
        np.testing.assert_array_equal(sliding_mmd_squared(k,3),np.zeros(20))
        x=np.r_[np.zeros((10,1)),np.ones((10,1))]
        k,_=kernel_matrix(x,'linear')
        self.assertEqual(np.argmax(sliding_mmd_squared(k,3)),10)


if __name__=='__main__':unittest.main()
