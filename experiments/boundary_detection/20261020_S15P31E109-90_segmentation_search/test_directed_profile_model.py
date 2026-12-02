import json
import unittest
import numpy as np
from search import HERE
from directed_profile_model import configurations
from context_neighbor_pool import nearest_k_squared
from verify_directed_curves import direct_ratio


class DirectedProfileTests(unittest.TestCase):
    def test_equal_representation_grid(self):
        c=json.loads((HERE/'config_directed_profile.json').read_text());specs=configurations(c)
        for rep in c['representations']:self.assertEqual(sum(s.get('representation')==rep for s in specs.values()),672)
        self.assertEqual(sum(s['family']=='inherited' for s in specs.values()),4)

    def test_float64_high_dimension_matches_direct(self):
        rng=np.random.default_rng(90);query=rng.random((10,170));examples=rng.random((20,170))
        expected=np.sort(np.sum((query[:,None,:]-examples[None,:,:])**2,axis=2),axis=1)[:,:3]
        np.testing.assert_allclose(nearest_k_squared(query,examples,3),expected,rtol=1e-12,atol=1e-12)

    def test_ambiguous_zero_ratio(self):
        x=np.ones(170);self.assertEqual(direct_ratio(x,[x,x,x],[x,x,x]),.5)


if __name__=='__main__':unittest.main()
