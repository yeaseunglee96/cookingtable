import unittest
import numpy as np
from search import interval_scores,select_peaks,folds_for


class SegmentationTests(unittest.TestCase):
    def test_perfect_intervals_score_one(self):
        s=[dict(start_s=0,end_s=5),dict(start_s=5,end_s=10)]
        m=interval_scores([5],s,10)
        self.assertEqual(m['gt_matched_miou'],1)
        self.assertEqual(m['symmetric_matched_iou'],1)

    def test_oversegmentation_penalized(self):
        s=[dict(start_s=0,end_s=10)]
        m=interval_scores([2,4,6,8],s,10)
        self.assertAlmostEqual(m['gt_matched_miou'],.2)
        self.assertAlmostEqual(m['symmetric_matched_iou'],.04)

    def test_single_pred_cannot_explain_multiple_gt(self):
        s=[dict(start_s=0,end_s=5),dict(start_s=5,end_s=10)]
        self.assertAlmostEqual(interval_scores([],s,10)['gt_matched_miou'],.25)

    def test_flat_plateau_has_only_one_peak(self):
        score=np.array([0.,0.,5.,5.,5.,5.,0.,0.])
        self.assertEqual(len(select_peaks(score,4,1,'budget_6')),1)

    def test_source_group_not_split(self):
        items=[dict(id='a',source_group='x'),dict(id='b',source_group='x'),dict(id='c',source_group='y')]
        folds=folds_for(items,'seed',2)
        self.assertEqual(folds['a'],folds['b'])
        self.assertNotEqual(folds['a'],folds['c'])


if __name__=='__main__':unittest.main()
