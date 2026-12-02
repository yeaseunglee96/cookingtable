import itertools
import unittest
import numpy as np
from independent_segment_costs import costs,shortest_path_objective
from segment_template_energy import FeatureMoments,interval_energies
from ordered_segment_energy import energies
from segment_path_fast import decode_uncapped


class IndependentCostTests(unittest.TestCase):
    def test_direct_cdist_decomposition_all_small_intervals(self):
        rng=np.random.default_rng(55);m=FeatureMoments(np.arange(14)/2,rng.random((14,9)),6.82);edges=np.array([0,.17,.83,2.61,4.13,6.82]);whole=rng.random((7,9));halves=rng.random((7,2,9));d=np.array([.1,.5,1,2,4,8,20]);idx=np.triu_indices(len(edges),1)
        for half in [False,True]:
            family='query_halves' if half else 'query_whole';actual=costs(m,edges,family);expected=energies(m,edges) if half else interval_energies(m,edges)
            np.testing.assert_allclose(actual[idx],expected[idx],atol=1e-12,rtol=0)
            for short,alpha in [('0',0),('025',.25),('1',1)]:
                family=('reference_halves_a' if half else 'reference_whole_a')+short;c=halves if half else whole
                expected=energies(m,edges,c,d,alpha) if half else interval_energies(m,edges,c,d,alpha)
                actual=costs(m,edges,family,c,d);np.testing.assert_allclose(actual[idx],expected[idx],atol=1e-12,rtol=0)
                sample=costs(m,edges,family,c,d,[(0,5),(1,2)]);np.testing.assert_allclose(sample,[actual[0,5],actual[1,2]],atol=1e-12,rtol=0)

    def test_separate_graph_optimum_equals_exhaustive_and_fast(self):
        rng=np.random.default_rng(554)
        for n in [2,4,7,9]:
            edges=np.r_[0,np.cumsum(rng.random(n-1)+.1)];u=rng.normal(0,.2,n-2);e=np.zeros((n,n));e[np.triu_indices(n,1)]=rng.random(n*(n-1)//2)
            for weight,spacing in itertools.product([0,.3,2],[0,.5,2]):
                actual=shortest_path_objective(edges,u,e,weight,spacing);paths=[]
                for bits in itertools.product([False,True],repeat=n-2):
                    ids=[j+1 for j,b in enumerate(bits) if b]
                    if any(edges[b]-edges[a]<spacing-1e-9 for a,b in zip(ids,ids[1:])):continue
                    path=[0]+ids+[n-1];paths.append(sum(u[j-1] for j in ids)-weight*sum(e[i,j] for i,j in zip(path,path[1:])))
                self.assertAlmostEqual(actual,max(paths),places=12);self.assertAlmostEqual(actual,decode_uncapped(edges,u,e,weight,spacing)['objective'],places=12)


if __name__=='__main__':unittest.main()
