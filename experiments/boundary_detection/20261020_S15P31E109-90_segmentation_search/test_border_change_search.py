import unittest
from border_change_search import training_rankings


def row(fold, tp, iou):
    return dict(fold=fold, tp=tp, n_pred=2, n_ref=2, f1=tp/2,
                gt_matched_miou=iou, symmetric_matched_iou=iou, iou_sum=2*iou, n_gt_segments=2)


class SelectionTests(unittest.TestCase):
    def test_heldout_performance_cannot_change_ranking(self):
        a = {'a': [row(0, 0, 0), row(1, 2, .1)], 'b': [row(0, 2, 1), row(1, 0, .9)]}
        before = training_rankings(a, 0, 'boundary_f1')[0]
        self.assertEqual(max(before)[1], 'a')
        a['a'][0] = row(0, 2, 1);a['b'][0] = row(0, 0, 0)
        self.assertEqual(training_rankings(a, 0, 'boundary_f1')[0], before)

    def test_objectives_and_restriction_use_same_training_scores(self):
        a = {'a': [row(0, 0, 0), row(1, 2, .1)], 'b': [row(0, 2, 1), row(1, 0, .9)]}
        f1 = training_rankings(a, 0, 'boundary_f1')[0]
        iou = training_rankings(a, 0, 'interval_iou')[0]
        self.assertEqual(max(f1)[1], 'a');self.assertEqual(max(iou)[1], 'b')
        self.assertEqual(max((v, k) for v, k in f1 if k == 'b')[1], 'b')

    def test_tie_is_stable_and_empty_training_rejected(self):
        a = {'a': [row(0, 1, .5), row(1, 1, .5)], 'b': [row(0, 2, 1), row(1, 1, .5)]}
        self.assertEqual(max(training_rankings(a, 0, 'boundary_f1')[0])[1], 'b')
        with self.assertRaises(AssertionError):
            training_rankings({'a': [row(0, 1, .5)]}, 0, 'boundary_f1')


if __name__ == '__main__':
    unittest.main()
