import itertools
import json
import unittest
from search import HERE
from score_case_model import configurations,condition


class GridTests(unittest.TestCase):
    def test_full_cross_product_and_controls(self):
        cfg=json.loads((HERE/'config_score_case_search.json').read_text());specs=configurations(cfg)
        self.assertEqual(len(specs),1394)
        cases=[s for s in specs.values() if s['family']=='score_case']
        actual={(s['feature_view'],s['aggregation'],s['base_objective'],s['case_weight'],s['score_floor'],s['spacing_s'],s['cap_per_min']) for s in cases}
        expected={(v,a,o,w,f,s,c) for v,a,(o,w),f,s,c in itertools.product(cfg['feature_views'],cfg['aggregations'],list(itertools.product(cfg['base_objectives'],cfg['case_weights']))+[(None,1.)],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min'])}
        self.assertEqual(actual,expected);self.assertEqual(len(actual),1344)
        self.assertEqual(len({condition(s) for s in specs.values()}),10)
        self.assertEqual(sum(s['family']=='frozen_joint75' for s in specs.values()),2)
        self.assertEqual(sum(s['family']=='regrid_joint75' for s in specs.values()),48)


if __name__=='__main__':unittest.main()
