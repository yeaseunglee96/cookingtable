import unittest
import numpy as np
from boundary_ranking import ranking_curve


def row(t,score,vid='a'):return dict(video_id=vid,time_s=t,score=score)


class BoundaryRankingTests(unittest.TestCase):
    def test_multiple_candidates_do_not_multiply_one_reference(self):
        curve,ap=ranking_curve([row(1,.5),row(1.5,.5)],dict(a=[1]))
        self.assertEqual(len(curve),1);self.assertEqual(curve[0]['tp'],1);self.assertEqual(ap,.5)

    def test_matching_reroutes_ambiguous_candidate(self):
        records=[row(1.75,.9),row(.5,.8)]
        curve,ap=ranking_curve(records,dict(a=[1,2.5]))
        self.assertEqual([r['tp'] for r in curve],[1,2]);self.assertEqual(ap,1)

    def test_ties_are_whole_groups_and_video_identity_is_preserved(self):
        records=[row(1,.5),row(50,.5),row(1,.5,'b')]
        for variant in [records,list(reversed(records))]:
            curve,ap=ranking_curve(variant,dict(a=[1],b=[1]))
            self.assertEqual(len(curve),1);self.assertAlmostEqual(ap,2/3)

    def test_all_thresholds_match_independent_graph_solver(self):
        rng=np.random.default_rng(90)
        for _ in range(12):
            truth={vid:sorted(rng.uniform(0,20,6)) for vid in ['a','b']}
            records=[row(float(t),float(s),vid) for vid in truth for t,s in zip(rng.uniform(0,20,30),rng.choice([.2,.4,.6,.8],30))]
            curve,ap=ranking_curve(records,truth);other,other_ap=ranking_curve(records,truth,True)
            self.assertEqual(curve,other);self.assertEqual(ap,other_ap)


if __name__=='__main__':unittest.main()
