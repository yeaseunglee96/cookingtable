import importlib.util
from pathlib import Path
import unittest
import numpy as np

spec=importlib.util.spec_from_file_location('context_round',Path(__file__).with_name('run.py'))
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

class Tests(unittest.TestCase):
    def item(self):
        # Two stationary states with a single change before time4.
        e=np.zeros((9,2),np.float32);e[:4,0]=1;e[4:,1]=1
        diff=np.zeros((9,46),np.float32);diff[:,45]=1;diff[4,:45]=.2
        return {'id':'synthetic','times':np.arange(9,dtype=float),'mask':np.ones(9,bool),'original':'g',
                'bounds':[4.],'features':{'difference':np.column_stack([diff,diff*0]),
                    'embedding':np.column_stack([e,e*0]),'structure':np.column_stack([e,e*0])}}
    def test_contrast_finite_and_change_sensitive(self):
        i=self.item();s=np.zeros(9,np.float32);x=mod.descriptors(i,s,'embedding')
        self.assertTrue(np.isfinite(x).all());self.assertGreater(x.shape[1],4)
        # Embedding blocks follow 4 common +3*8 cheap descriptors.
        first_embedding=4+3*8
        self.assertGreater(x[4,first_embedding],x[2,first_embedding])
    def test_proposal_misses_count_as_fn(self):
        i=self.item();i.update(duration=9,meta={'segments':[]})
        # p.metric requires metadata for short-boundary extraction. Patch only that helper.
        original=mod.p.ev.short_boundaries;mod.p.ev.short_boundaries=lambda meta:[]
        try:
            out=mod.p.metric([i],{'synthetic':np.full(9,-1.)},.5,1)
            self.assertEqual(out['micro']['3']['fn'],1)
        finally:mod.p.ev.short_boundaries=original
    def test_no_candidate_target_leak_into_descriptors(self):
        i=self.item();s=np.linspace(0,1,9,dtype=np.float32)
        a=mod.descriptors(i,s,'combined');i['bounds']=[1.,2.,8.]
        np.testing.assert_array_equal(a,mod.descriptors(i,s,'combined'))

if __name__=='__main__':unittest.main()
