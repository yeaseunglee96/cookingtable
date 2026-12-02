import json
import unittest
from search import HERE
from view_profile_model import configurations


class ViewProfileTests(unittest.TestCase):
    def test_three_old_grids_and_controls_keep_exact_specs(self):
        cfg=json.loads((HERE/'config_view_profiles.json').read_text());new=configurations(cfg);old=json.loads((HERE/'runs/20261020_wave41_content_profiles32/configurations.json').read_text())['configs']
        shared=set(new)&set(old);self.assertEqual(len(shared),2020)
        for ident in shared:self.assertEqual(new[ident],old[ident])
        old_views={i for i,s in new.items() if s.get('representation') in ['legacy4','fixed4','assignment4']};self.assertEqual(len(old_views),2016)

    def test_equal_grids_change_only_representation(self):
        cfg=json.loads((HERE/'config_view_profiles.json').read_text());items=configurations(cfg);self.assertEqual(len(items),3364)
        grids=[{tuple((k,v) for k,v in s.items() if k!='representation') for s in items.values() if s.get('representation')==rep} for rep in cfg['representations']]
        self.assertTrue(all(len(g)==672 and g==grids[0] for g in grids))
        self.assertEqual(cfg['view_content_profiles'],{'fullfixed4':'fixed4','fullassignment4':'assignment4'})

    def test_full_view_feature_derivation_uses_same_cost_protocol(self):
        before=json.loads((HERE/'config_tile_content.json').read_text());after=json.loads((HERE/'config_letterbox_content.json').read_text())
        for key in before:
            if key not in ['source_feature_set','cache_id']:self.assertEqual(before[key],after[key],key)
        self.assertNotEqual(before['source_feature_set'],after['source_feature_set'])
        self.assertFalse(after['new_encoder_forwards']);self.assertFalse(after['new_trainable_head']);self.assertFalse(after['paid_api_calls_allowed'])


if __name__=='__main__':unittest.main()
