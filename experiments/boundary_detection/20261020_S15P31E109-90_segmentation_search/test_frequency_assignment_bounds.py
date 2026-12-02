import unittest
import numpy as np
from frequency_assignment_bounds import assignment_bounds


def exhaustive(n_predictions, edges, targets):
    eligible = {p: [] for p in range(n_predictions)}
    for p, g in edges:
        eligible[p].append(g)
    outcomes = []

    def visit(p, used, hits):
        if p == n_predictions:
            outcomes.append((len(used), hits));return
        visit(p+1, used, hits)
        for g in eligible[p]:
            if g not in used:
                visit(p+1, used | {g}, hits+int(g in targets))

    visit(0, set(), 0)
    maximum = max(n for n, _ in outcomes)
    hits = [h for n, h in outcomes if n == maximum]
    return maximum, min(hits), max(hits)


class AssignmentTests(unittest.TestCase):
    def test_one_prediction_can_hit_either_group(self):
        r = assignment_bounds(1, 2, [(0, 0), (0, 1)], {0})
        self.assertEqual((r['tp'], r['minimum_hits'], r['maximum_hits']), (1, 0, 1))

    def test_cardinality_has_priority_over_group_hits(self):
        r = assignment_bounds(2, 2, [(0, 0), (0, 1), (1, 0)], {0})
        self.assertEqual((r['tp'], r['minimum_hits'], r['maximum_hits']), (2, 1, 1))

    def test_empty_and_isolated_nodes(self):
        for p, g in [(0, 0), (0, 3), (3, 0), (3, 3)]:
            r = assignment_bounds(p, g, [], set(range(g)))
            self.assertEqual((r['tp'], r['minimum_hits'], r['maximum_hits']), (0, 0, 0))

    def test_120_random_graphs_against_full_enumeration(self):
        rng = np.random.default_rng(2026102051)
        for _ in range(120):
            p, g = map(int, rng.integers(0, 7, 2))
            edges = [(i, j) for i in range(p) for j in range(g) if rng.random() < .4]
            targets = {j for j in range(g) if rng.random() < .5}
            r = assignment_bounds(p, g, edges, targets)
            self.assertEqual((r['tp'], r['minimum_hits'], r['maximum_hits']), exhaustive(p, edges, targets))


if __name__ == '__main__':
    unittest.main()
