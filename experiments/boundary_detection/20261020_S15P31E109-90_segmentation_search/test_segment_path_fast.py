import itertools
import unittest
import numpy as np
from segment_path_decoder import decode
from segment_path_fast import decode_uncapped


class FastPathTests(unittest.TestCase):
    def test_random_and_tied_paths_equal_scalar_oracle(self):
        rng=np.random.default_rng(552)
        for n,quantized in itertools.product([2,4,7,13,31],[False,True]):
            edges=np.r_[0,np.cumsum(rng.random(n-1)+.1)];u=rng.normal(0,.3,n-2);cost=np.full((n,n),np.inf);upper=rng.random(n*(n-1)//2)
            if quantized:u=np.round(u);upper=np.round(upper)
            cost[np.triu_indices(n,1)]=upper
            for weight,spacing in itertools.product([0.,.1,2.],[0.,.5,2.]):
                expected=decode(edges,u,cost,weight,spacing);actual=decode_uncapped(edges,u,cost,weight,spacing)
                self.assertAlmostEqual(expected['objective'],actual['objective'],places=12);self.assertEqual(expected['edge_indices'],actual['edge_indices'])
                np.testing.assert_array_equal(expected['times'],actual['times'])

    def test_nonpositive_and_endpoint_spacing(self):
        edges=[0,.1,2.9,3.];cost=np.zeros((4,4));actual=decode_uncapped(edges,[1.,1.],cost,1.,spacing=2.)
        self.assertEqual(actual['times'].tolist(),[.1,2.9])
        self.assertEqual(decode_uncapped(edges,[0.,0.],cost,0.)['times'].tolist(),[])


if __name__=='__main__':unittest.main()
