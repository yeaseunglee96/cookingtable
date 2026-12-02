import json
import unittest
from search import HERE
from reciprocal_profile_model import configurations,condition


class ReciprocalGridTests(unittest.TestCase):
    def test_matched_control_budget_and_pure_cue_uniqueness(self):
        cfg=json.loads((HERE/'config_reciprocal_profiles.json').read_text());values=configurations(cfg)
        self.assertEqual(len(values)*32,87616);self.assertEqual(len(values)*128,350464)
        self.assertEqual(len({condition(s) for s in values.values()}),6)
        pure=[s for s in values.values() if s['family']=='reciprocal_profile' and s['base_objective'] is None]
        self.assertEqual(len(pure),4*2*2*24)
        self.assertTrue(all(s['profile_weight']==1 for s in pure))
        frozen=[s for s in values.values() if s['family']=='frozen_joint75']
        self.assertTrue(all(set(s)=={'family','base_objective'} for s in frozen))


if __name__=='__main__':unittest.main()
