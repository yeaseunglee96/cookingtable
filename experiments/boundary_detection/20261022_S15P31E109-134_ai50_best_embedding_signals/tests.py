"""Mathematical checks for KTS objective and one-to-one evaluation."""
import itertools
import unittest
import numpy as np
from signals import prefix_stats,segment_cost,kts_cuts,kts_signals,threshold_events
import temporal as c


class Checks(unittest.TestCase):
    def test_kernel_scatter_equals_centered_features(self):
        e=np.random.default_rng(2).normal(size=(13,7));p,q=prefix_stats(e)
        for a in range(10):
            for b in range(a+1,14):
                z=e[a:b];expected=((z-z.mean(0))**2).sum()
                self.assertAlmostEqual(float(segment_cost(p,q,a,b)),expected,places=9)

    def test_dp_matches_exhaustive_global_optimum(self):
        rng=np.random.default_rng(133)
        for _ in range(20):
            e=rng.normal(size=(12,5));p,q=prefix_stats(e)
            for k in [1,2,3]:
                feasible=[x for x in itertools.combinations(range(3,10),k) if min(np.diff([0,*x,12]))>=3]
                cost=lambda cuts:sum(float(segment_cost(p,q,a,b)) for a,b in zip([0,*cuts],[*cuts,12]))
                actual=kts_cuts(e,[k])[k]
                self.assertAlmostEqual(cost(actual),min(map(cost,feasible)),places=9)

    def test_planted_cuts_and_linear_kernel_rotation(self):
        e=np.repeat(np.eye(3),6,axis=0)
        self.assertEqual(kts_cuts(e,[2])[2],[6,12])
        rotation=np.linalg.qr(np.random.default_rng(7).normal(size=(3,3)))[0]
        self.assertEqual(kts_cuts(e@rotation,[2])[2],[6,12])

    def test_local_split_alignment(self):
        e=np.r_[np.tile([1.,0.],(10,1)),np.tile([0.,1.],(10,1))]
        cfg=dict(kts_rates_per_minute=[2,4,8],kts_min_length_samples=3,kts_vote_sigma_s=1,local_split_windows_s=[2,4,8])
        signals,score,cuts=kts_signals(e,np.arange(20),20,cfg)
        self.assertEqual(np.argmax(signals[:,0]),10)
        self.assertEqual(np.argmax(signals[:,1]),10)
        self.assertTrue(np.isfinite(signals).all())

    def test_nms_and_endpoints(self):
        t=np.arange(7);s=np.array([1,.9,.1,.8,.2,.7,1])
        np.testing.assert_array_equal(threshold_events(t,s,6,.5,3),[3])
        np.testing.assert_array_equal(threshold_events(t,np.array([0,.9,0,.8,0,.7,0]),6,.5,3),[1,5])

    def test_matching_max_cardinality(self):
        rng=np.random.default_rng(133)
        for _ in range(300):
            pred=np.sort(rng.uniform(0,10,rng.integers(0,5)));ref=np.sort(rng.uniform(0,10,rng.integers(0,5)))
            best=0
            for k in range(1,min(len(pred),len(ref))+1):
                for a in itertools.combinations(range(len(pred)),k):
                    for b in itertools.permutations(range(len(ref)),k):
                        if all(abs(pred[i]-ref[j])<=1+1e-9 for i,j in zip(a,b)):best=max(best,k)
            self.assertEqual(c.counts(pred,ref,1),(best,len(pred)-best,len(ref)-best))


if __name__=='__main__':unittest.main()
