"""Small exhaustive checks of optimizer objectives and independent metric logic."""
import itertools
import unittest
import numpy as np
import ruptures as rpt
from methods import novelty,budget_pelt
from run import match,coverage
from validate import ordered_match


def all_segmentations(n,min_size=2):
    for k in range(n//min_size):
        for b in itertools.combinations(range(min_size,n-min_size+1),k):
            edges=(0,*b,n)
            if min(np.diff(edges))>=min_size:
                yield list(edges[1:])


class Checks(unittest.TestCase):
    def setUp(self):
        x=np.random.default_rng(109).normal(size=(10,3))
        self.x=x/np.linalg.norm(x,axis=1,keepdims=True)

    def test_checkerboard_exact_contraction(self):
        x=self.x
        w=3
        t=np.arange(-w,w)+.5
        g=np.exp(-.5*(t/(w/2))**2)
        g[:w]/=g[:w].sum();g[w:]/=g[w:].sum();g[w:]*=-1
        actual=novelty(x,w)
        for i in range(w,len(x)-w+1):
            block=x[i-w:i+w]
            expected=np.sum((block@block.T)*np.outer(g,g))
            self.assertAlmostEqual(actual[i],expected,places=12)

    def test_fixed_count_kernel_objective(self):
        algo=rpt.KernelCPD(kernel='linear',min_size=2,jump=1).fit(self.x)
        for k in (1,2,3):
            answer=algo.predict(n_bkps=k)
            brute=min(algo.cost.sum_of_costs(b) for b in all_segmentations(len(self.x)) if len(b)==k+1)
            self.assertAlmostEqual(algo.cost.sum_of_costs(answer),brute,places=10)

    def test_pelt_l2_penalized_optimality(self):
        self.check_pelt('linear')

    def test_pelt_rbf_penalized_optimality(self):
        self.check_pelt('rbf')

    def check_pelt(self,kernel):
        algo=rpt.KernelCPD(kernel=kernel,min_size=2,jump=1).fit(self.x)
        for pen in (.01,.1,.5,2.):
            answer=algo.predict(pen=pen)
            objective=algo.cost.sum_of_costs(answer)+pen*(len(answer)-1)
            brute=min(algo.cost.sum_of_costs(b)+pen*(len(b)-1) for b in all_segmentations(len(self.x)))
            self.assertAlmostEqual(objective,brute,places=8)

    def test_penalty_budget_no_label_count_input(self):
        for kernel in ('linear','rbf'):
            algo=rpt.KernelCPD(kernel=kernel,min_size=2,jump=1).fit(self.x)
            for cap in (1,2,3):
                b,record=budget_pelt(algo,cap)
                self.assertLessEqual(len(b),cap)
                self.assertEqual(b,algo.predict(pen=record['chosen_penalty'])[:-1])

    def test_matching_independent_count_and_error(self):
        rng=np.random.default_rng(17)
        for _ in range(120):
            pred=rng.uniform(0,10,size=rng.integers(0,9)).tolist()
            refs=rng.uniform(0,10,size=rng.integers(0,9)).tolist()
            for tol in (.5,1,2,5):
                pairs=match(pred,refs,tol)
                independent,error=ordered_match(pred,refs,tol)
                self.assertEqual(len(pairs),independent)
                self.assertAlmostEqual(sum(abs(pred[c]-refs[r]) for r,c in pairs),error,places=9)

    def test_context_overlap_is_not_double_counted(self):
        self.assertEqual(coverage([1,2,9],10,2),7)
        self.assertEqual(coverage([],10,2),0)


if __name__=='__main__':
    unittest.main()
