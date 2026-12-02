"""Video-domain embedding context ablation using immutable InternVideo caches."""
import importlib.util
from pathlib import Path
import shutil
import sys
import numpy as np

H=Path(__file__).resolve().parent;R=H.parents[2]
MOBILE=H.with_name('20261026_S15P31E109-193_mobile_context')
s=importlib.util.spec_from_file_location('mobile_round',MOBILE/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=m.p

def main():
    # Reuse the same code path and dimensionality-free contrast descriptors.
    m.H=H
    original_load=p.am.load_features;receipts={}
    validation=p.read(p.A/'internvideo-encoder-validation.json');assert validation['status']=='PASS'
    manifest=p.read(p.A/'features/internvideo/manifest.json');assert manifest['dataset_sha256']==p.sha(p.DATA/'data/dataset.json')
    def load(root,meta):
        raw=original_load(root,meta)
        path=p.A/'features/internvideo'/(meta['id']+'.npz');receipt=p.read(path.with_suffix('.json'))
        assert p.sha(path)==receipt['sha256']
        with np.load(path,allow_pickle=False) as z:
            np.testing.assert_array_equal(raw['timestamps_s'],z['timestamps']);e=z['embedding'].copy()
        assert e.shape==(len(raw['timestamps_s']),1024) and np.isfinite(e).all()
        raw['embedding']=e
        receipts[meta['id']]={'id':meta['id'],'original':meta['original_sha256'],'split':meta['split'],
                             'feature_sha256':receipt['sha256'],'encoder':validation['actual_encoder']}
        return raw
    p.am.load_features=load
    original_dump=p.dump
    def dump(path,obj):
        path=Path(path)
        if path.name=='protocol.json':
            obj=dict(obj);obj['actual_encoder']=validation['actual_encoder'];obj['dimension']=1024
            obj['encoder_weights_sha256']=validation['weight_sha256'];obj['cached_precision']=validation['actual_parameter_dtype']
            obj['video_encoder_inputs']=list(receipts.values());obj['cache_manifest_sha256']=p.sha(p.A/'features/internvideo/manifest.json')
            obj['cache_preprocessing']={'definition':'frozen historical InternVideo4s/16frame/224central-crop embeddings, old extractor receipt is source of truth',
                'new_encoder_forwards_this_round':0,'model_comparison_caveat':'encoder/preprocessing/time context differ, not a pure architecture-only comparison'}
            obj['source_sha256'][str(Path(__file__).relative_to(R))]=p.sha(__file__)
            obj['source_sha256'][str((MOBILE/'run.py').relative_to(R))]=p.sha(MOBILE/'run.py')
            for f in [Path(__file__),MOBILE/'run.py']:
                target=path.parent/'source'/f.relative_to(R);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,target)
            obj['hypothesis']='video-domain 4second motion context may reject persistent action changes more reliably than image-domain pooled features'
            obj['loader_limitation']='legacy loader also validates/reads Gemma metadata/cache, not used as verifier embedding input; production adapter should remove redundant reads'
        original_dump(path,obj)
    p.dump=dump;m.main()

if __name__=='__main__':main()
