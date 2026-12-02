import itertools
import unittest
from configuration_oracle import frontier,fractional_oracle


class ConfigurationOracleTests(unittest.TestCase):
    def test_global_ratio_differs_from_local_f1_choice(self):
        a=[dict(tp=60,n_pred=60,n_ref=100),dict(tp=75,n_pred=110,n_ref=100)]
        b=[dict(tp=0,n_pred=0,n_ref=100)]
        score,selected,trace=fractional_oracle([a,b])
        self.assertEqual(selected[0]['tp'],75)
        self.assertAlmostEqual(score,150/310)
        self.assertLess(abs(trace[-1]['residual']),1e-10)

    def test_frontier_and_fractional_solution_match_exhaustive_choices(self):
        choices=[[dict(tp=t,n_pred=p,n_ref=n) for t,p in options] for n,options in
                 [(4,[(1,1),(2,4),(2,8)]),(7,[(0,0),(3,3),(5,10)]),(3,[(1,2),(2,4),(2,6)])]]
        brute=max(2*sum(r['tp'] for r in rs)/sum(r['n_pred']+r['n_ref'] for r in rs) for rs in itertools.product(*choices))
        score,selected,_=fractional_oracle([frontier(rs) for rs in choices])
        self.assertAlmostEqual(score,brute)


if __name__=='__main__':unittest.main()
