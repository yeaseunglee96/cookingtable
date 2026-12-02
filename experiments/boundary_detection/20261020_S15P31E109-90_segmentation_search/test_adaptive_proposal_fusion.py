import itertools
import unittest
import numpy as np
from adaptive_proposal_fusion import optimal_subset,events_for,select,distinct_proposals


class OptimalSpacingTest(unittest.TestCase):
    def test_matches_exhaustive_feasible_subsets(self):
        rng=np.random.default_rng(90)
        for _ in range(12):
            t=np.sort(rng.choice(np.arange(20)/2,7,replace=False));s=rng.uniform(.1,3,7)
            for distance,limit in itertools.product([.5,1,2],[1,2,4]):
                best=0
                for n in range(limit+1):
                    for idx in itertools.combinations(range(len(t)),n):
                        if all(t[b]-t[a]>=distance-1e-9 for a,b in zip(idx,idx[1:])):best=max(best,float(s[list(idx)].sum()))
                got=optimal_subset(t,s,distance,limit)
                self.assertAlmostEqual(float(s[got].sum()),best)

    def test_no_repeated_source_votes_and_empty(self):
        e=events_for([('a',[1,1.1,1.2]),('b',[1.1])],.5,60)
        self.assertTrue(all(x['votes']==2 for x in e))
        self.assertEqual(optimal_subset([],[],1,3),[])

    def test_duplicate_source_lists_count_once(self):
        proposals=distinct_proposals([('a',[1,2]),('b',[2,1,1]),('c',[1,3])])
        self.assertEqual(len(proposals),2)
        self.assertEqual(proposals[0][0],'a+b')
        events=events_for(proposals,.1,60)
        self.assertEqual(max(e['votes'] for e in events),2)

    def test_optimal_can_beat_greedy_spacing(self):
        events=[dict(first=t,median=t,spread=0,votes=1,unit=s) for t,s in [(1,4),(2,7),(3,4)]]
        spec=dict(minimum_votes=1,position='first',weighting='unit',cap_per_min=3,distance_s=2,selector='optimal')
        got,_=select(events,spec,60)
        np.testing.assert_array_equal(got,[1,3])


if __name__=='__main__':unittest.main()
