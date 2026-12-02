import unittest
import numpy as np
from adaptive_count_fusion import threshold_for,pick
from adaptive_proposal_fusion import select


class AdaptiveCountTests(unittest.TestCase):
    def test_distinct_high_group_and_affine_score_invariance(self):
        x=np.array([10,9,1,1,1.],float)
        for method in ['otsu','largest_gap','knee']:
            threshold=threshold_for(x,method,'reject');self.assertTrue(1<threshold<9)
            transformed=threshold_for(3*x+7,method,'reject')
            np.testing.assert_array_equal(x>=threshold,3*x+7>=transformed)

    def test_flat_and_empty_are_explicit_policies(self):
        for method in ['otsu','largest_gap','knee']:
            self.assertIsNone(threshold_for([],method,'keep'))
            self.assertIsNone(threshold_for([2,2,2],method,'reject'))
            self.assertEqual(threshold_for([2,2,2],method,'keep'),2)

    def test_fixed_controls_equal_previous_greedy_selector(self):
        events=[dict(first=t,median=t,spread=0,votes=1,unit=w) for t,w in [(1,4),(1.3,6),(5,2),(9,1),(17,3),(33,5)]]
        for cap in [3,6]:
            s=dict(position='median',weighting='unit',minimum_votes=1,distance_s=2,method='cap_'+str(cap),flat_policy=None)
            got,_,_=pick(events,s,60)
            expected,_=select(events,dict(s,cap_per_min=cap,selector='greedy'),60)
            np.testing.assert_array_equal(got,expected)


if __name__=='__main__':unittest.main()
