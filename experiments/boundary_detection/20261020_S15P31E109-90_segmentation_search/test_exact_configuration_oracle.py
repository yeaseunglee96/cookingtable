from fractions import Fraction
import itertools
import random
import unittest
from configuration_oracle import frontier, fractional_oracle
from exact_configuration_oracle import exact_oracle, count_dynamic_oracle, integer_certificate


class ExactOracleTests(unittest.TestCase):
    def test_global_ratio_differs_from_local(self):
        choices = [[dict(tp=60, n_pred=60, n_ref=100), dict(tp=75, n_pred=110, n_ref=100)],
                   [dict(tp=0, n_pred=0, n_ref=100)]]
        score, selected, trace = exact_oracle(choices)
        self.assertEqual(score, Fraction(150, 310))
        self.assertEqual(selected[0]['tp'], 75)
        self.assertEqual(trace[-1]['integer_residual'], 0)
        self.assertEqual(count_dynamic_oracle(choices)[0], score)

    def test_120_random_tables_against_exhaustive_and_float(self):
        rng = random.Random(5090)
        for case in range(120):
            choices = []
            for video in range(rng.randrange(1, 5)):
                reference = rng.randrange(1, 8)
                rows = []
                for _ in range(rng.randrange(1, 5)):
                    count = rng.randrange(0, 14)
                    rows.append(dict(tp=rng.randrange(min(reference, count)+1), n_pred=count, n_ref=reference))
                choices.append(rows)
            brute = max(Fraction(2*sum(r['tp'] for r in selected), sum(r['n_pred']+r['n_ref'] for r in selected))
                        for selected in itertools.product(*choices))
            score, _, _ = exact_oracle([frontier(rows) for rows in choices])
            self.assertEqual(score, brute, case)
            self.assertEqual(count_dynamic_oracle(choices)[0], brute, case)
            self.assertEqual(integer_certificate(choices, score)[0], 0, case)
            floating, _, _ = fractional_oracle(choices)
            self.assertAlmostEqual(floating, float(brute), places=14)

    def test_certificate_detects_unattained_lower_ratio(self):
        choices = [[dict(tp=1, n_pred=1, n_ref=2), dict(tp=2, n_pred=3, n_ref=2)]]
        self.assertGreater(integer_certificate(choices, Fraction(1, 2))[0], 0)
        self.assertEqual(integer_certificate(choices, Fraction(4, 5))[0], 0)

    def test_reject_inconsistent_truth_or_invalid_counts(self):
        for choices in [[], [[]], [[dict(tp=2, n_pred=1, n_ref=2)]],
                        [[dict(tp=0, n_pred=0, n_ref=2), dict(tp=1, n_pred=1, n_ref=3)]]]:
            with self.assertRaises(AssertionError):
                exact_oracle(choices)
            with self.assertRaises(AssertionError):
                count_dynamic_oracle(choices)


if __name__ == '__main__':
    unittest.main()
