import unittest
import itertools
import numpy as np
from proposal_context import proposal_background_indices,source_support,mix_score,select_weighted_candidates


class ProposalContextTests(unittest.TestCase):
    def test_background_filter_after_snapping_and_deduplication(self):
        times=np.arange(0,10,.5)
        np.testing.assert_array_equal(proposal_background_indices(times,[5],[2.9],1),[])
        np.testing.assert_array_equal(proposal_background_indices(times,[5],[2.49,2.51,5.5,9],1),[5])

    def test_one_vote_per_source(self):
        np.testing.assert_allclose(source_support([1,1.4,4],[('a',[1,1.2]),('b',[1.3])],.2),[.5,1,0])

    def test_optimal_spacing_can_beat_greedy(self):
        np.testing.assert_array_equal(select_weighted_candidates([1,2,3],[.8,1,.8],1.5,0),[1,3])
        np.testing.assert_array_equal(select_weighted_candidates([1,2,3],[.8,1,.8],1.5,0,1),[2])

    def test_no_quota_fill_and_exact_spacing(self):
        np.testing.assert_array_equal(select_weighted_candidates([1,2],[.4,.4],1,.5,100),[])
        np.testing.assert_array_equal(select_weighted_candidates([1,2],[.6,.6],1,.5),[1,2])

    def test_fixed_mixtures_stay_bounded(self):
        for mode in ['template','with_hsv','with_votes','with_both']:
            np.testing.assert_allclose(mix_score([.5],[.5],[.5],mode),[.5])
            score=mix_score([0,1],[1,0],[1,0],mode)
            self.assertTrue(np.all((score>=0)&(score<=1)))

    def test_dynamic_program_matches_exhaustive_utility(self):
        times=np.array([.2,.8,1.1,1.8,2.5,3.,3.4])
        scores=np.array([.4,.7,.6,.9,.3,.8,.65]);floor=.45;spacing=.8
        for cap in [None,1,3]:
            best=0
            for flags in itertools.product([False,True],repeat=len(times)):
                chosen=np.flatnonzero(flags)
                if cap is not None and len(chosen)>cap:continue
                if len(chosen)>1 and np.any(np.diff(times[chosen])<spacing-1e-9):continue
                best=max(best,float((scores[chosen]-floor).sum()))
            result=select_weighted_candidates(times,scores,spacing,floor,cap)
            actual=sum(scores[np.flatnonzero(times==t)[0]]-floor for t in result)
            self.assertAlmostEqual(actual,best)
