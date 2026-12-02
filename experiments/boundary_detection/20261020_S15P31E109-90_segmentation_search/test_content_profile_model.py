import json
import unittest
from search import HERE
from content_profile_model import configurations


class ContentProfileTests(unittest.TestCase):
    def test_four_equal672_grids_and_four_controls(self):
        cfg=json.loads((HERE/'config_content_profiles.json').read_text());specs=configurations(cfg);self.assertEqual(len(specs),2692)
        grids=[{tuple((k,v) for k,v in s.items() if k!='representation') for s in specs.values() if s.get('representation')==rep} for rep in cfg['representations']]
        self.assertTrue(all(len(g)==672 and g==grids[0] for g in grids));self.assertEqual(sum(s['family']=='inherited' for s in specs.values()),4)

    def test_legacy_grid_exactly_matches_committed_w38(self):
        cfg=json.loads((HERE/'config_content_profiles.json').read_text());before=json.loads((HERE/'runs/20261020_wave38_directed_profiles32/configurations.json').read_text())['configs'];count=0
        for ident,spec in configurations(cfg).items():
            if spec.get('representation')!='legacy4':continue
            self.assertEqual(before[ident],spec);count+=1
        self.assertEqual(count,672)


if __name__=='__main__':unittest.main()
