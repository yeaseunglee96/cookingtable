import json
import unittest
import numpy as np
from search import HERE
from joint_profile_model import joint_vectors,weighted_neighbors,configurations


class JointTests(unittest.TestCase):
    def test_weighted_distance_identity(self):
        rng=np.random.default_rng(42);a=rng.normal(size=(9,68));b=rng.normal(size=(9,68))
        for weight in [.25,.5,.75]:
            z=joint_vectors(a,b,weight);actual=((z[1:]-z[0])**2).sum(axis=1);expected=(1-weight)*((a[1:]-a[0])**2).sum(axis=1)+weight*((b[1:]-b[0])**2).sum(axis=1)
            np.testing.assert_allclose(actual,expected,rtol=1e-14,atol=1e-13)

    def test_neighbors_match_explicit_joint_differences(self):
        rng=np.random.default_rng(420);qa=rng.normal(size=(9,4));qb=rng.normal(size=(9,4));ra=rng.normal(size=(7,4));rb=rng.normal(size=(7,4));weights={'a':.25,'b':.5,'c':.75}
        actual=weighted_neighbors(qa,qb,ra,rb,weights)
        for name,weight in weights.items():
            q=joint_vectors(qa,qb,weight);r=joint_vectors(ra,rb,weight);expected=np.sort(((q[:,None]-r[None,:])**2).sum(axis=2),axis=1)[:,:3]
            np.testing.assert_allclose(actual[name],expected,rtol=1e-13,atol=1e-13)

    def test_short_reference_bank_and_zero_vectors(self):
        q=np.zeros((5,68));r=np.zeros((1,68));found=weighted_neighbors(q,q,r,r,{'joint':.5})['joint'];self.assertEqual(found.shape,(5,1));np.testing.assert_array_equal(found,0)

    def test_equal672_grids_and_unchanged_endpoint_specs(self):
        cfg=json.loads((HERE/'config_joint_profiles.json').read_text());specs=configurations(cfg);old=json.loads((HERE/'runs/20261020_wave41_content_profiles32/configurations.json').read_text())['configs'];self.assertEqual(len(specs),3364)
        grids=[{tuple((k,v) for k,v in s.items() if k!='representation') for s in specs.values() if s.get('representation')==rep} for rep in cfg['representations']]
        self.assertTrue(all(len(grid)==672 and grid==grids[0] for grid in grids));checked=0
        for ident,spec in specs.items():
            if spec.get('representation') in ['legacy4','assignment4']:self.assertEqual(old[ident],spec);checked+=1
        self.assertEqual(checked,1344)


if __name__=='__main__':unittest.main()
