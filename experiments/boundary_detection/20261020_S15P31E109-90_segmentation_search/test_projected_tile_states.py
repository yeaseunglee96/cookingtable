import math
import unittest
import numpy as np
from projected_tile_states import summarize


class ProjectedTileTests(unittest.TestCase):
    def test_scalar_projection_and_rank_reconstruction(self):
        rng=np.random.default_rng(90);t=rng.normal(size=(3,16,9));g=rng.normal(size=(3,9));p=rng.normal(size=(9,4));actual=summarize(t,g,p)
        for n in range(3):
            values=[]
            for tile in t[n]:
                norm=math.sqrt(math.fsum(float(x*x) for x in tile));values.append([math.fsum(float(x*y)/norm for x,y in zip(tile,p[:,k])) for k in range(4)])
            values=np.array(values);np.testing.assert_allclose(actual['positioned'][n],values.reshape(-1)/4,atol=1e-14,rtol=0)
            expected=np.array([[sorted(values[:,k])[rank] for k in range(4)] for rank in range(16)])
            np.testing.assert_allclose(actual['sorted'][n],expected.reshape(-1)/4,atol=1e-14,rtol=0)

    def test_tile_list_permutation_and_positive_rescaling(self):
        rng=np.random.default_rng(91);t=rng.normal(size=(4,16,8));g=rng.normal(size=(4,8));p=rng.normal(size=(8,5));original=summarize(t,g,p);other=summarize(t[:,::-1],g,p)
        np.testing.assert_allclose(original['sorted'],other['sorted'],atol=1e-14,rtol=0);self.assertFalse(np.allclose(original['positioned'],other['positioned']))
        scaled=summarize(t*rng.uniform(.1,10,size=(4,16,1)),g*3,p)
        for key in original:np.testing.assert_allclose(original[key],scaled[key],atol=1e-14,rtol=0)

    def test_same_global_mean_different_tile_occupancy(self):
        first=np.tile([1.,0.],(16,1));second=np.array([[1.,1.]]*8+[[1.,-1.]]*8)
        r=summarize(np.array([first,second]),np.array([[1.,0.],[1.,0.]]),np.eye(2))
        np.testing.assert_array_equal(r['global_projected'][0],r['global_projected'][1]);self.assertGreater(np.linalg.norm(r['sorted'][0]-r['sorted'][1]),.1)
        with self.assertRaises(AssertionError):summarize(np.zeros((1,16,2)),np.ones((1,2)),np.eye(2))


if __name__=='__main__':unittest.main()
