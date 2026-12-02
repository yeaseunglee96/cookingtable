import json
from types import SimpleNamespace
import unittest
import numpy as np
from search import HERE
from retrieved_profile_model import RetrievedProfiles, configurations
from video_reference_retrieval import METHODS


class RetrievedProfileTests(unittest.TestCase):
    def test_equal_grids_and_exact_old_joint_specs(self):
        cfg = json.loads((HERE/'config_retrieved_profiles.json').read_text(encoding='utf-8'))
        self.assertEqual(cfg['representations'], ['joint75', *METHODS])
        self.assertEqual(cfg['retrieval_reference_methods'], list(METHODS))
        specs = configurations(cfg)
        self.assertEqual(len(specs), 4036)
        for rep in cfg['representations']:
            self.assertEqual(sum(s.get('representation') == rep for s in specs.values()), 672)
        old = json.loads((HERE/'runs/20261020_wave42_joint_profiles32/configurations.json').read_text(encoding='utf-8'))['configs']
        common = {k: v for k, v in old.items() if v.get('representation') == 'joint75' or v['family'] == 'inherited'}
        self.assertEqual(len(common), 676)
        self.assertEqual({k: specs[k] for k in common}, common)

    def test_only_selected_references_enter_original_ratio(self):
        model = object.__new__(RetrievedProfiles)
        model.curves = {}
        model.retrieval_subsets = {(0, 'q', 'mix1'): ['a']}
        model.times = {'q': np.array([0., .25, .5])}
        model.archive = SimpleNamespace(anchors={(0, 'q'): np.array([.125, .375])})
        calls = []
        def pair(q, ref, fold, representation, window, mode):
            calls.append((q, ref, fold, representation, window, mode))
            self.assertEqual(ref, 'a')
            return np.array([[1., 2, 3], [0., 0, 0], [2., 3, 4]]), np.array([[4., 5, 6], [0., 0, 0], [1., 2, 3]])
        model.pair = pair
        row = model.query(0, 'q', 'mix1', 2, 'uniform')
        expected = np.array([5/7, .5, 2/5])
        np.testing.assert_allclose(row['native'], expected, rtol=0, atol=1e-15)
        np.testing.assert_allclose(row['candidate'], [(5/7+.5)/2, (.5+2/5)/2], rtol=0, atol=1e-15)
        self.assertEqual(row['neutral_frames'], 1)
        self.assertEqual(calls, [('q', 'a', 0, 'joint75', 2, 'uniform')])
        self.assertIs(model.query(0, 'q', 'mix1', 2, 'uniform'), row)
        self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
