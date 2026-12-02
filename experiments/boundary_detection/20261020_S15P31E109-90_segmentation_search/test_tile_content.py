import itertools
import unittest
import numpy as np
from tile_content_features import compare,reduce_cost
from verify_assignment_cycles import minimum_cycle_diagonal


class TileContentTests(unittest.TestCase):
    def test_reordering_has_no_matched_content_change(self):
        left=np.eye(4);right=left[[2,0,3,1]];scores,_=reduce_cost(1-left@right.T)
        self.assertGreater(scores[0],0);self.assertAlmostEqual(scores[1],0);self.assertAlmostEqual(scores[2],0)

    def test_changed_descriptor_remains_visible(self):
        left=np.eye(5)[:4];right=left.copy();right[-1]=np.eye(5)[4]
        scores,_=reduce_cost(1-left@right.T);np.testing.assert_allclose(scores,[.25,.25,.25])

    def test_nearest_matching_loses_multiplicity(self):
        left=np.eye(2)[[0,0,0,1]];right=np.eye(2)[[0,1,1,1]];scores,_=reduce_cost(1-left@right.T)
        self.assertAlmostEqual(scores[1],.5);self.assertAlmostEqual(scores[2],0)

    def test_constant_sequence_and_full_window_edges(self):
        x=np.repeat(np.eye(4)[None,:,:],20,axis=0);scores,valid,p=compare(x,1,1)
        np.testing.assert_allclose(scores,0);self.assertEqual(np.flatnonzero(valid).tolist(),list(range(3,18)))
        self.assertTrue(np.all(p[~valid]==-1))

    def test_cycle_certificate_agrees_with_exhaustive_assignment(self):
        cost=np.random.default_rng(41).uniform(size=(1,4,4));values=[];perms=list(itertools.permutations(range(4)))
        for perm in perms:values.append(float(cost[0,np.arange(4),perm].sum()))
        diagonals=minimum_cycle_diagonal(np.repeat(cost,len(perms),axis=0),np.asarray(perms))
        for value,diagonal in zip(values,diagonals):self.assertEqual(abs(value-min(values))<1e-12,diagonal>=-1e-10)


if __name__=='__main__':unittest.main()
