import json
import unittest
from search import HERE
from local_profile_model import configurations
from verify_local_profiles_v2 import check_configuration_grid
from view_profile_model import configurations as view_configurations


class LocalProfileTests(unittest.TestCase):
    def test_actual_checker_handles_six_and_five_grids_and_rejects_missing_member(self):
        cfg = json.loads((HERE/'config_local_profiles.json').read_text(encoding='utf-8'))
        current = configurations(cfg)
        self.assertEqual(check_configuration_grid(current, cfg), 4032)
        missing = dict(current)
        del missing[next(k for k, s in current.items() if s['family'] != 'inherited')]
        with self.assertRaises(AssertionError):
            check_configuration_grid(missing, cfg)
        oldcfg = json.loads((HERE/'config_view_profiles.json').read_text(encoding='utf-8'))
        self.assertEqual(check_configuration_grid(view_configurations(oldcfg), oldcfg), 3360)

    def test_old_three_grids_and_controls_have_identical_ids_and_specs(self):
        cfg = json.loads((HERE/'config_local_profiles.json').read_text(encoding='utf-8'))
        current = configurations(cfg)
        old = json.loads((HERE/'runs/20261020_wave41_content_profiles32/configurations.json').read_text(encoding='utf-8'))['configs']
        shared = set(current) & set(old)
        self.assertEqual(len(shared), 2020)
        for ident in shared:
            self.assertEqual(current[ident], old[ident])
        self.assertEqual(sum(s.get('representation') in ['legacy4', 'fixed4', 'assignment4'] for s in current.values()), 2016)

    def test_six_equal_grids_change_only_representation(self):
        cfg = json.loads((HERE/'config_local_profiles.json').read_text(encoding='utf-8'))
        current = configurations(cfg)
        self.assertEqual(len(current), 4036)
        grids = [{tuple((k, v) for k, v in s.items() if k != 'representation') for s in current.values() if s.get('representation') == rep} for rep in cfg['representations']]
        self.assertTrue(all(len(g) == 672 and g == grids[0] for g in grids))
        self.assertEqual(cfg['local_content_profiles'], {k: k for k in ['center4', 'top4', 'contrast4']})
        for key in ['paid_api_calls_allowed', 'new_encoder_training', 'new_trainable_head']:
            self.assertFalse(cfg[key])


if __name__ == '__main__':
    unittest.main()
