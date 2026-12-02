import copy
import json
import unittest
from collections import Counter
from search import HERE,config_id
from motion_boundary_grid import configurations,condition


class MotionBoundaryGridTests(unittest.TestCase):
    def setUp(self):self.cfg=json.loads((HERE/'config_motion_boundary_search.json').read_text(encoding='utf-8'))

    def test_coverage_and_one_pure_cue_without_duplicate_base(self):
        settings=configurations(self.cfg);counts=Counter(condition(s) for s in settings.values())
        self.assertEqual(len(settings),4556);self.assertEqual(len(counts),26)
        new=[s for s in settings.values() if s['family']=='motion_boundary']
        self.assertEqual(len(new),4536);self.assertEqual(sum(s['base_objective'] is None for s in new),648)
        self.assertTrue(all(s['cue_weight']==1 for s in new if s['base_objective'] is None))
        self.assertTrue(all(s['cap_per_min'] is None for s in new))
        self.assertEqual(set(counts[k] for k in counts if k not in ['frozen_joint75','regrid_joint75']),{189})

    def test_original_control_identities(self):
        settings=configurations(self.cfg)
        for objective in ['boundary_f1','interval_iou']:
            spec=dict(family='frozen_joint75',base_objective=objective)
            self.assertEqual(settings[config_id(spec)],spec)
        old=json.loads((HERE/'runs/20261021_wave57_temporal_boundaries32/configurations.json').read_text())['configs']
        old_controls={k:v for k,v in old.items() if v['family'] in ['frozen_joint75','regrid_joint75']}
        self.assertEqual(len(old_controls),20)
        self.assertTrue(all(settings[k]==v for k,v in old_controls.items()))

    def test_reject_count_quota_and_unfrozen_views(self):
        for key,value in [('new_policy_cap',3),('views',['unknown']),('half_widths_s',[1,2,4])]:
            cfg=copy.deepcopy(self.cfg);cfg[key]=value
            with self.assertRaises(AssertionError):configurations(cfg)


if __name__=='__main__':unittest.main()
