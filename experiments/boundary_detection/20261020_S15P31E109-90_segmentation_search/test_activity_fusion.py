import json
import unittest
import numpy as np
from search import HERE
from activity_fusion import configurations,profile_exemplars,profile_ratio


class ActivityFusionTests(unittest.TestCase):
    def test_zero_distance_is_neutral_not_positive(self):
        score,count=profile_ratio([(np.array([[0.],[0.],[1.]]),np.array([[0.],[1.],[0.]]))])
        np.testing.assert_array_equal(score,[.5,1.,0.]);self.assertEqual(count,1)

    def test_profile_negative_distance_checked_after_4fps_snapping(self):
        times=np.arange(0,10,.25)
        positive,negative,fallback=profile_exemplars(times,[5],[2.91,2.62,1.5,9],2,'proposals')
        np.testing.assert_array_equal(positive,[20]);np.testing.assert_array_equal(negative,[10]);self.assertFalse(fallback)

    def test_empty_proposal_background_falls_back_without_dropping_video(self):
        times=np.arange(0,12,.25)
        positive,negative,fallback=profile_exemplars(times,[5],[5.1],2,'proposals')
        self.assertTrue(fallback);self.assertGreater(len(negative),0)
        self.assertTrue(np.all(times[negative]%1==0));self.assertTrue(np.all(abs(times[negative]-5)>2))
        _,empty_negative,empty_fallback=profile_exemplars(times,[5],[],2,'proposals')
        self.assertTrue(empty_fallback);np.testing.assert_array_equal(empty_negative,negative)

    def test_effective_grid_has_two_controls_and_no_duplicate_pure_profile(self):
        cfg=json.loads((HERE/'proposed_activity_fusion.json').read_text());specs=list(configurations(cfg).values())
        counts={family:sum(s['family']==family for s in specs) for family in {s['family'] for s in specs}}
        self.assertEqual(counts,dict(inherited=2,profile_only=144,hybrid_boundary_f1=432,hybrid_interval_iou=432))
        self.assertTrue(all(s['base_policy'] is None and s['profile_weight']==1 for s in specs if s['family']=='profile_only'))


if __name__=='__main__':unittest.main()
