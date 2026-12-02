import itertools
import unittest
from selected_tolerance_diagnostic import greedy_count, graph_count, counts


class FixedToleranceTests(unittest.TestCase):
    def test_small_exhaustive_threshold_graphs_match_sorted_greedy(self):
        subsets = [list(s) for n in range(4) for s in itertools.combinations(range(4), n)]
        for pred, truth, tol in itertools.product(subsets, subsets, [0, .5, 1, 3]):
            self.assertEqual(greedy_count(pred, truth, tol), graph_count(pred, truth, tol))

    def test_duplicates_compete_and_tolerance_includes_endpoints(self):
        self.assertEqual(greedy_count([1, 1], [1], 0), 1)
        self.assertEqual(greedy_count([1], [1, 1], 0), 1)
        self.assertEqual(greedy_count([2], [1], 1), 1)
        self.assertEqual(greedy_count([2+2e-9], [1], 1), 0)
        self.assertEqual(greedy_count([4], [1], 3), 1)

    def test_metrics_keep_predictions_and_all_unmatched_truth(self):
        row = counts(2, 5, 4)
        self.assertEqual((row['fp'], row['fn']), (3, 2))
        self.assertEqual(row['precision'], .4); self.assertEqual(row['recall'], .5)
        self.assertAlmostEqual(row['f1'], 4/9)


if __name__ == '__main__': unittest.main()
