import json
import unittest
import numpy as np
from search import HERE
from regional_joint_profile_model import RegionalJointProfiles, configurations
from verify_regional_joint_profiles import check_configuration_grid


class RegionalJointTests(unittest.TestCase):
    def test_three_old_grids_and_controls_keep_exact_ids_and_specs(self):
        cfg = json.loads((HERE/'config_regional_joint_profiles.json').read_text(encoding='utf-8'))
        current = configurations(cfg)
        old = json.loads((HERE/'runs/20261020_wave42_joint_profiles32/configurations.json').read_text(encoding='utf-8'))['configs']
        shared = set(current) & set(old)
        self.assertEqual(len(shared), 2020)
        for ident in shared:
            self.assertEqual(current[ident], old[ident])

    def test_six_equal_grids_pass_actual_checker_and_missing_member_fails(self):
        cfg = json.loads((HERE/'config_regional_joint_profiles.json').read_text(encoding='utf-8'))
        current = configurations(cfg)
        self.assertEqual(len(current), 4036)
        self.assertEqual(check_configuration_grid(current, cfg), 4032)
        grids = [{tuple((k, v) for k, v in s.items() if k != 'representation') for s in current.values() if s.get('representation') == rep} for rep in cfg['representations']]
        self.assertTrue(all(len(g) == 672 and g == grids[0] for g in grids))
        missing = dict(current)
        del missing[next(k for k, s in missing.items() if s['family'] != 'inherited')]
        with self.assertRaises(AssertionError):
            check_configuration_grid(missing, cfg)

    def test_actual_pair_uses_distinct_region_and_weight_before_neighbor_choice(self):
        rng = np.random.default_rng(46)
        model = object.__new__(RegionalJointProfiles)
        model.sources = {'joint75': 'assignment4', 'center75': 'center4', 'top75': 'top4', 'contrast75': 'contrast4'}
        model.data = {}; model.positive = {}; model.negative = {}
        for vid, n in [('q', 4), ('r', 5)]:
            for rep in ['legacy4', *model.sources.values()]:
                model.data[vid, rep, 2] = rng.normal(size=(n, 68))
        bank = dict(positive_indices=[0, 2, 4], background_indices=[1, 3])
        model.banks = {(0, 'r', 2, 'uniform'): bank}
        results = []
        for name, source in model.sources.items():
            positive, negative = model.pair('q', 'r', 0, name, 2, 'uniform')
            qa, ra = model.data['q', 'legacy4', 2], model.data['r', 'legacy4', 2]
            qb, rb = model.data['q', source, 2], model.data['r', source, 2]
            distance = .25*np.sum((qa[:, None]-ra[None])**2, axis=-1) + .75*np.sum((qb[:, None]-rb[None])**2, axis=-1)
            np.testing.assert_allclose(positive, np.sort(distance[:, bank['positive_indices']], axis=1), rtol=0, atol=2e-12)
            np.testing.assert_allclose(negative, np.sort(distance[:, bank['background_indices']], axis=1), rtol=0, atol=2e-12)
            results.append(positive)
        self.assertTrue(all(not np.array_equal(results[0], v) for v in results[1:]))


if __name__ == '__main__':
    unittest.main()
