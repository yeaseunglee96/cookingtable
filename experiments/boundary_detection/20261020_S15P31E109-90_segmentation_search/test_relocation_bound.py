import unittest
import numpy as np
from audit_relocation_bound import ordered_tp,graph_tp


class RelocationBoundTests(unittest.TestCase):
    def test_earliest_match_preserves_two_matches_where_nearest_first_can_fail(self):
        self.assertEqual(ordered_tp([0,1],[-1,0],1),2)
        self.assertEqual(graph_tp([0,1],[-1,0],1),2)

    def test_sorted_interval_matching_agrees_with_graph_on_random_small_inputs(self):
        rng=np.random.default_rng(90)
        for _ in range(100):
            truth=rng.integers(0,20,size=rng.integers(0,9))/4;pred=rng.integers(0,20,size=rng.integers(0,9))/4;tolerance=float(rng.choice([0,.25,.5,1,2]))
            self.assertEqual(ordered_tp(truth,pred,tolerance),graph_tp(truth,pred,tolerance))


if __name__=='__main__':unittest.main()
