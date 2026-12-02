import json
from types import SimpleNamespace
import unittest
import numpy as np
from search import HERE
from event_candidate_rules import RULES, candidate_indices
from event_profile_model import configurations, rule_for_config, SavedJointProfiles
from verify_event_candidates import independent_candidates


class EventProfileTests(unittest.TestCase):
    def test_equal_rule_grid_and_exact676_old_control_specs(self):
        cfg = json.loads((HERE/'config_event_profiles.json').read_text())
        configs = configurations(cfg); self.assertEqual(len(configs), 4036)
        for rule in RULES: self.assertEqual(sum(rule_for_config(s) == rule for s in configs.values()), 672)
        old = json.loads((HERE/'runs'/cfg['joint_endpoint_curve_source_run']/'configurations.json').read_text())['configs']
        shared = {k: s for k, s in configs.items() if rule_for_config(s) in ['all', None]}
        self.assertEqual(len(shared), 676); self.assertEqual(shared, {k: old[k] for k in shared})

    def test_independent_scalar_geometry_matches480_irregular_rule_cases(self):
        rng = np.random.default_rng(49)
        for _ in range(80):
            times = np.cumsum(rng.uniform(.01, 2, 12)); scores = rng.choice([.2, .4, .5, .51, .55, .7, .9], 12)
            for rule in RULES:
                np.testing.assert_array_equal(candidate_indices(times, scores, rule, .5), independent_candidates(times, scores, rule, .5))

    def test_saved_score_adapter_preserves_raw_and_hybrid_arithmetic(self):
        obj = SavedJointProfiles.__new__(SavedJointProfiles)
        obj.curves = {(0, 'q', 'joint75', 2, 'uniform'): dict(candidate=np.array([.2, .8]))}
        obj.archive = SimpleNamespace(base={(0, 'q', 'boundary_f1'): np.array([.6, .4])})
        spec = dict(representation='joint75', profile_window_s=2, negative_mode='uniform', base_policy=None, profile_weight=1.)
        np.testing.assert_array_equal(obj.score(0, 'q', spec), [.2, .8])
        spec.update(base_policy='boundary_f1', profile_weight=.25)
        np.testing.assert_allclose(obj.score(0, 'q', spec), [.5, .5], atol=1e-15, rtol=0)
        with self.assertRaises(AssertionError): obj.query(0, 'q', 'assignment4', 2, 'uniform')


if __name__ == '__main__': unittest.main()
