"""Adversarial matching checks, independent of real benchmark outcomes."""
import unittest
from run import match, metrics


class MatchingTests(unittest.TestCase):
    def test_duplicate_predictions_do_not_raise_recall(self):
        pairs,_=match([1.,1.1,1.2],[1.],1.)
        self.assertEqual(len(pairs),1)
        self.assertEqual(metrics(len(pairs),3,1)['precision'],1/3)

    def test_one_prediction_cannot_hit_two_close_boundaries(self):
        pairs,_=match([1.],[.9,1.1],.2)
        self.assertEqual(len(pairs),1)

    def test_maximum_cardinality_precedes_closest_pair(self):
        # Greedy nearest match 0->0.1 would lose the second valid pair.
        pairs,_=match([0.,.9],[.1,-.8],.85)
        self.assertEqual(set(pairs),{(0,1),(1,0)})

    def test_adaptive_window_is_per_reference(self):
        pairs,_=match([1.2,3.2],[1.,3.],[.1,.5])
        self.assertEqual(pairs,[(1,1)])

    def test_dense_predictions_recall_one_but_bad_precision(self):
        pairs,_=match(list(range(100)),[10,30,50,70],0.)
        m=metrics(len(pairs),100,4)
        self.assertEqual(m['recall'],1.)
        self.assertLess(m['f1'],.08)

    def test_empty_and_perfect(self):
        self.assertEqual(match([], [1], 1),([],[]))
        self.assertEqual(metrics(2,2,2)['f1'],1.)


if __name__=='__main__':
    unittest.main()
