import itertools
import json
import unittest
from search import HERE
from segment_path_grid import configurations


class PathGridTests(unittest.TestCase):
    def test_full_predeclared_grid_and_no_new_count_cap(self):
        cfg=json.loads((HERE/'config_segment_path_search.json').read_text());all_specs=configurations(cfg);new=[s for s in all_specs.values() if s['family']=='segment_path']
        actual={(s['energy_family'],s['base_objective'],s['energy_weight'],s['score_floor'],s['spacing_s']) for s in new}
        self.assertEqual(actual,set(itertools.product(cfg['energy_families'],cfg['base_objectives'],cfg['energy_weights'],cfg['floors'],cfg['spacing_s'])))
        self.assertEqual(len(new),576);self.assertEqual(len(all_specs),596)
        self.assertTrue(all(s['cap_per_min'] is None for s in all_specs.values() if s['family']!='frozen_joint75'))
        self.assertEqual(sum(s['family']=='frozen_joint75' for s in all_specs.values()),2)


if __name__=='__main__':unittest.main()
