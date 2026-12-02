import unittest
from types import SimpleNamespace
import numpy as np
import json
from search import HERE
from paired_profile_model import PairedProfiles, configurations
from paired_reference_pool import METHODS


class PairedProfileModelTests(unittest.TestCase):
    def test_equal_grid_and_historical_joint_control_specs(self):
        cfg = json.loads((HERE/'config_paired_profiles.json').read_text())
        configs = configurations(cfg)
        self.assertEqual(len(configs), 4036)
        for rep in cfg['representations']:
            self.assertEqual(sum(s.get('representation') == rep for s in configs.values()), 672)
        old = json.loads((HERE/'runs'/cfg['joint_endpoint_curve_source_run']/'configurations.json').read_text())['configs']
        shared = {k: s for k, s in configs.items() if s.get('representation') == 'joint75' or s['family'] == 'inherited'}
        self.assertEqual(len(shared), 676)
        self.assertEqual(shared, {k: old[k] for k in shared})

    def test_all_variants_share_one_admissible_pair_pass_and_native_interpolation(self):
        obj = PairedProfiles.__new__(PairedProfiles)
        obj.curves = {}; obj.references = {(2, 'q'): ['b', 'a']}; obj.groups = {'a': 'x', 'b': 'y'}
        obj.times = {'q': np.arange(4)/4}; obj.archive = SimpleNamespace(anchors={(2, 'q'): np.array([.125, .5])})
        calls = []
        def pair(q, ref, fold, rep, window, mode):
            calls.append((q, ref, fold, rep, window, mode))
            return np.array([[1], [2], [3], [4]]), np.array([[4], [3], [2], [1]])
        obj.pair = pair
        first = obj.query(2, 'q', 'paired3', 2, 'proposals')
        self.assertEqual(calls, [('q', 'b', 2, 'joint75', 2, 'proposals'), ('q', 'a', 2, 'joint75', 2, 'proposals')])
        self.assertEqual(len(obj.curves), 5)
        for method in METHODS:
            row = obj.query(2, 'q', method, 2, 'proposals')
            np.testing.assert_array_equal(row['candidate'], np.interp([.125, .5], obj.times['q'], row['native']))
        self.assertEqual(len(calls), 2)
        self.assertIs(first, obj.query(2, 'q', 'paired3', 2, 'proposals'))

    def test_joint_control_uses_existing_curve_without_pair_queries(self):
        obj = PairedProfiles.__new__(PairedProfiles)
        row = dict(native=np.array([.1, .2]), candidate=np.array([.15]), neutral_frames=0)
        obj.curves = {(0, 'q', 'joint75', 2, 'uniform'): row}
        self.assertIs(obj.query(0, 'q', 'joint75', 2, 'uniform'), row)


if __name__ == '__main__': unittest.main()
