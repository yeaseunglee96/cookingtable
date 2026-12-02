import json
import unittest
import numpy as np
from search import HERE
from late_profile_model import fuse_native,configurations


class LateTests(unittest.TestCase):
    def test_disagreeing_cues_preserved_by_either(self):
        a=np.array([.9,.1,.5,0.,1.]);b=np.array([.1,.9,.5,1.,0.])
        np.testing.assert_array_equal(fuse_native(a,b,'mean'),[.5,.5,.5,.5,.5])
        np.testing.assert_array_equal(fuse_native(a,b,'maximum'),[.9,.9,.5,1.,1.])
        np.testing.assert_array_equal(fuse_native(a,b,'minimum'),[.1,.1,.5,0.,0.])

    def test_fuse_before_interpolation_changes_crossing_peak(self):
        a=np.array([0.,1.]);b=1-a
        before=np.interp([.5],[0,1],fuse_native(a,b,'maximum'))
        after=fuse_native(np.interp([.5],[0,1],a),np.interp([.5],[0,1],b),'maximum')
        self.assertEqual(before[0],1.);self.assertEqual(after[0],.5)

    def test_invalid_operator_or_score_rejected(self):
        with self.assertRaises(ValueError):fuse_native(np.zeros(2),np.zeros(2),'unknown')
        with self.assertRaises(AssertionError):fuse_native(np.array([1.1]),np.array([0.]),'mean')

    def test_equal_grids_and_unchanged_endpoint_specs(self):
        cfg=json.loads((HERE/'config_late_profiles.json').read_text());specs=configurations(cfg);old=json.loads((HERE/'runs/20261020_wave41_content_profiles32/configurations.json').read_text())['configs']
        self.assertEqual(len(specs),3364)
        grids=[{tuple((k,v) for k,v in s.items() if k!='representation') for s in specs.values() if s.get('representation')==rep} for rep in cfg['representations']]
        self.assertTrue(all(len(g)==672 and g==grids[0] for g in grids))
        endpoints={i:s for i,s in specs.items() if s.get('representation') in ['legacy4','assignment4']}
        self.assertEqual(len(endpoints),1344)
        self.assertTrue(all(old[i]==s for i,s in endpoints.items()))


if __name__=='__main__':unittest.main()
