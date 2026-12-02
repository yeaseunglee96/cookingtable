import itertools
import unittest
import numpy as np
from segment_template_energy import FeatureMoments,interval_energies
from ordered_segment_energy import energies,ordered_banks,prototypes
from test_segment_templates import direct_span


class OrderedSegmentTests(unittest.TestCase):
    def test_reversal_changes_ordered_cost_but_not_whole_span_cost(self):
        x=np.array([[0.,0.],[0.,0.],[1.,0.],[1.,0.]])
        forward=FeatureMoments(np.arange(4)/2,x,2.);reverse=FeatureMoments(np.arange(4)/2,x[::-1],2.)
        c=np.array([[[-1.,0.],[1.,0.]]]);lengths=[2.]
        self.assertAlmostEqual(energies(forward,[0,2],c,lengths)[0,1],0.)
        self.assertAlmostEqual(energies(reverse,[0,2],c,lengths)[0,1],8/60)
        a=interval_energies(forward,[0,2],np.zeros((1,2)),lengths)[0,1]
        b=interval_energies(reverse,[0,2],np.zeros((1,2)),lengths)[0,1]
        self.assertAlmostEqual(a,b)

    def test_all_ordered_intervals_against_direct_subtraction(self):
        rng=np.random.default_rng(551);m=FeatureMoments(np.arange(10)/2,rng.random((10,7)),4.83);edges=[0,.2,.8,1.57,3.24,4.83];c=rng.random((5,2,7));d=np.array([.3,1.,2.,4.,7.])
        for alpha in [0,.25,1.]:
            cost=energies(m,edges,c,d,alpha,block=2)
            for i,j in itertools.combinations(range(len(edges)),2):
                start,end=edges[i],edges[j];middle=(start+end)/2;w1,x=direct_span(m,start,middle);w2,_=direct_span(m,middle,end)
                expected=min(w1@np.sum((x-p[0])**2,axis=1)+w2@np.sum((x-p[1])**2,axis=1)+alpha*(end-start)*np.log((end-start)/length)**2 for p,length in zip(c,d))/60
                self.assertAlmostEqual(cost[i,j],expected,places=12)
        own=energies(m,edges)
        whole=interval_energies(m,edges)
        ids=np.triu_indices(len(edges),1);self.assertTrue((own[ids]<=whole[ids]+1e-12).all())

    def test_banks_pool_original_duration_and_exclusions(self):
        class Fixture:pass
        q=Fixture();q.folds={'a':1,'query':0};q.groups={'a':'a','query':'q'};q.references={(0,'query'):['a']}
        m=FeatureMoments([0,.5,1.],np.array([[1.,0.],[0.,1.],[2.,0.]]),1.2)
        q.moments={'a':m};q.banks={(0,'a'):dict(starts=[.1],ends=[1.2],durations=np.array([1.1003]))}
        banks=ordered_banks(q);c,d=prototypes(q,banks,0,'query');self.assertEqual(c.shape,(1,2,2));np.testing.assert_array_equal(d,[1.1003])
        for k,(a,b) in enumerate([(.1,.65),(.65,1.2)]):
            w,x=direct_span(m,a,b);np.testing.assert_allclose(c[0,k],np.sum(w[:,None]*x,axis=0)/(b-a),atol=1e-14,rtol=0)
        q.folds['a']=0
        with self.assertRaises(AssertionError):prototypes(q,banks,0,'query')


if __name__=='__main__':unittest.main()
