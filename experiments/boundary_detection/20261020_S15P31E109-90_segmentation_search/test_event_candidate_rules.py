import unittest
import numpy as np
from event_candidate_rules import RULES, candidate_indices


class EventCandidateTests(unittest.TestCase):
    def test_all_control_is_exact_positive_utility_mask(self):
        times = np.array([.1, .3, 3., 8., 8.1]); scores = np.array([0, .5, .51, .9, .1])
        np.testing.assert_array_equal(candidate_indices(times, scores, 'all', .5), [2, 3])

    def test_constant_plateau_does_not_create_uniform_or_midpoint_cuts(self):
        for rule in RULES[1:]:
            np.testing.assert_array_equal(candidate_indices(np.arange(20), np.full(20, .7), rule, .5), [])
        self.assertEqual(len(candidate_indices(np.arange(20), np.full(20, .7), 'all', .5)), 20)

    def test_plateau_uses_temporal_midpoint_and_early_tie(self):
        times = [0, 1, 2, 3, 10, 11]; scores = [0, .8, .8, .8, .8, 0]
        np.testing.assert_array_equal(candidate_indices(times, scores, 'peaks', .5), [3])
        times = [0, 1, 2, 9, 10, 11]
        np.testing.assert_array_equal(candidate_indices(times, scores, 'peaks', .5), [2])

    def test_prominence_retains_distinct_peaks_but_removes_small_ripple(self):
        scores = [.1, .7, .68, .69, .1]
        np.testing.assert_array_equal(candidate_indices(np.arange(5), scores, 'peaks', .5), [1, 3])
        for rule in ['prom025', 'prom050']:
            np.testing.assert_array_equal(candidate_indices(np.arange(5), scores, rule, .5), [1])
        np.testing.assert_array_equal(candidate_indices(np.arange(5), scores, 'episode_peak', .5), [1])

    def test_positive_runs_separate_and_onset_requires_observed_crossing(self):
        scores = [.1, .6, .8, .55, .1, .9, .8, .1]
        np.testing.assert_array_equal(candidate_indices(np.arange(8), scores, 'episode_peak', .5), [2, 5])
        np.testing.assert_array_equal(candidate_indices(np.arange(8), scores, 'episode_start', .5), [1, 5])
        scores = [.6, .8, .6, .1, .9, .2]
        np.testing.assert_array_equal(candidate_indices(np.arange(6), scores, 'episode_peak', .5), [1, 4])
        np.testing.assert_array_equal(candidate_indices(np.arange(6), scores, 'episode_start', .5), [4])

    def test_empty_short_invalid_or_nonfinite_inputs(self):
        for rule in RULES:
            self.assertEqual(len(candidate_indices([], [], rule, .5)), 0)
        self.assertEqual(len(candidate_indices([1], [.9], 'peaks', .5)), 0)
        for times, scores, rule, floor in [([1, 1], [.5, .7], 'all', .5),
            ([2, 1], [.5, .7], 'all', .5), ([1], [np.nan], 'all', .5),
            ([1], [.5], 'unknown', .5), ([1], [.5], 'all', -1), ([1, 2], [.5], 'all', .5)]:
            with self.assertRaises(AssertionError): candidate_indices(times, scores, rule, floor)


if __name__ == '__main__': unittest.main()
