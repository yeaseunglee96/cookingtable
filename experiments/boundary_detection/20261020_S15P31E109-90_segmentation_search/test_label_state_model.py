import itertools
import json
import unittest
import numpy as np
from search import HERE,config_id
from label_state_model import configurations
from verify_state_paths import optimum


class LabelStateTests(unittest.TestCase):
    def test_segmental_optimum_against_exhaustive_paths(self):
        x=np.random.default_rng(40).normal(size=(7,3))
        for dwell in [1,2,3]:
            values=[]
            for states in itertools.product(range(3),repeat=7):
                edges=np.r_[0,np.flatnonzero(np.diff(states))+1,7]
                if np.min(np.diff(edges))<dwell:continue
                values.append(float(x[np.arange(7),states].sum()-.4*(len(edges)-2)))
            self.assertAlmostEqual(optimum(x,.4,dwell),max(values),places=10)

    def test_same48_grid_for_each_vocabulary(self):
        cfg=json.loads((HERE/'config_label_text_states.json').read_text());specs=configurations(cfg)
        self.assertEqual(len(specs),100)
        grids=[{tuple((k,v) for k,v in s.items() if k!='vocabulary') for s in specs.values() if s.get('vocabulary')==vocab} for vocab in cfg['vocabularies']]
        self.assertEqual(len(grids[0]),48);self.assertEqual(grids[0],grids[1])

    def test_generic_grid_exists_in_historical_w14(self):
        cfg=json.loads((HERE/'config_label_text_states.json').read_text());old=json.loads((HERE/'runs/20261020_wave14_clip_states_full32/configurations.json').read_text())['configs']
        count=0
        for spec in configurations(cfg).values():
            if spec.get('vocabulary')!='generic22':continue
            legacy={k:v for k,v in spec.items() if k!='vocabulary'};legacy['family']='clip_text_state_dp'
            self.assertEqual(old[config_id(legacy)],legacy);count+=1
        self.assertEqual(count,48)


if __name__=='__main__':unittest.main()
