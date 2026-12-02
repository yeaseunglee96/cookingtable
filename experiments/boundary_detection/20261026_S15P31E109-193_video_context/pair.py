"""Learned Siamese before/after relation, beyond scalar cosine summaries."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import sys
import numpy as np
import torch
from torch import nn

H=Path(__file__).resolve().parent;R=H.parents[2];MOBILE=H.with_name('20261026_S15P31E109-193_mobile_context')
s=importlib.util.spec_from_file_location('mobile_round',MOBILE/'run.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=m.p;c=m.c

class PairVerifier(nn.Module):
    def __init__(self,dim,width):
        super().__init__();assert (dim-4)%2==0;self.edim=(dim-4)//2
        self.shared=nn.Sequential(nn.Linear(self.edim,width),nn.LayerNorm(width),nn.GELU())
        self.output=nn.Sequential(nn.Linear(3*width+4,width),nn.GELU(),nn.Linear(width,1))
    def forward(self,x):
        l=self.shared(x[:,:self.edim]);r=self.shared(x[:,self.edim:2*self.edim])
        z=torch.cat([torch.abs(l-r),l*r,.5*(l+r),x[:,-4:]],dim=1)
        return self.output(z).squeeze(-1)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);ap.add_argument('--encoder',choices=['mobilenet','internvideo','gemma'],required=True);args=ap.parse_args()
    m.H=H;c.Verifier=PairVerifier
    original_load=p.am.load_features;cache_receipts={}
    def load(root,meta):
        raw=original_load(root,meta)
        if args.encoder!='mobilenet':
            name='internvideo' if args.encoder=='internvideo' else 'gemma'
            f=p.A/'features'/name/(meta['id']+'.npz');rec=p.read(f.with_suffix('.json'));assert p.sha(f)==rec['sha256']
            with np.load(f) as z:
                np.testing.assert_array_equal(raw['timestamps_s'],z['timestamps']);raw['embedding']=z['embedding'].copy()
            cache_receipts[meta['id']]={'id':meta['id'],'split':meta['split'],'sha256':rec['sha256']}
        return raw
    p.am.load_features=load
    def descriptor(item,scores,family):
        features=item['features']['embedding'];e=features[:,:features.shape[1]//2].astype(np.float64);t=item['times'];n=len(t)
        window=2. if m.CURRENT_WINDOW=='short' else 4.
        a=np.searchsorted(t,t-window,'left');b=np.arange(n);d=np.searchsorted(t,t+window,'left');nl=b-a;nr=d-b
        prefix=np.vstack([np.zeros((1,e.shape[1])),np.cumsum(e,axis=0)])
        left=(prefix[b]-prefix[a])/np.maximum(nl,1)[:,None];right=(prefix[d]-prefix[b])/np.maximum(nr,1)[:,None]
        diff=item['features']['difference'][:,:45];mag=np.linalg.norm(diff,axis=1)
        return np.column_stack([left,right,scores,mag,nl>0,nr>0]).astype(np.float32)
    m.compact_descriptor=descriptor
    original_dump=p.dump
    def dump(path,obj):
        path=Path(path)
        if path.name=='protocol.json':
            obj=dict(obj)
            if args.encoder=='mobilenet':
                enc=p.read(p.DATA/'features/extractor.json');identity=enc['encoder'];weights=enc['weights_sha256'];dimension=576
            else:
                enc=p.read(p.A/('internvideo-encoder-validation.json' if args.encoder=='internvideo' else 'gemma-encoder-validation.json'))
                identity=enc['actual_encoder'];weights=enc.get('weight_sha256','see frozen encoder validation');dimension=1024 if args.encoder=='internvideo' else 768
            obj.update(actual_encoder=identity,encoder_weights_sha256=weights,dimension=dimension,
                relation_model='shared projection+LayerNorm before/after vectors; abs difference/product/mean relation; MLP output',
                relation_windows_s=[2,4],actual_cache_receipts=list(cache_receipts.values()),
                hypothesis='scalar cosine/variance summaries discarded useful directional semantics; learned relation may separate event change from continued action',
                new_encoder_forwards_this_search=0)
            obj['source_sha256'][str(Path(__file__).relative_to(R))]=p.sha(__file__)
            obj['source_sha256'][str((MOBILE/'run.py').relative_to(R))]=p.sha(MOBILE/'run.py')
            for f in [Path(__file__),MOBILE/'run.py']:
                dest=path.parent/'source'/f.relative_to(R);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dest)
            obj['config']=dict(obj['config'],hypotheses=[obj['hypothesis']],verifier_model='PairVerifier')
        original_dump(path,obj)
    p.dump=dump;sys.argv=[sys.argv[0],'--run',args.run];m.main()

if __name__=='__main__':main()
