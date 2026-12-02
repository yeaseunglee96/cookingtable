"""Reuse W36 saved raw scores,including outer-training queries,without inference."""
import gzip
import json
import numpy as np
from search import HERE,sha


class QueryScoreArchive:
    def __init__(self,run):
        self.folder=HERE/'runs'/run
        self.protocol=json.loads((self.folder/'protocol.json').read_text())
        assert json.loads((self.folder/'validation.json').read_text())['status']=='passed'
        self.raw={};self.ranks={};self.anchors={};self.base={}
        with gzip.open(self.folder/'calibration_curves.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);q=r['outer_fold'],r['video_id'];key=q+(r['family'],r['profile_window_s'],r['negative_mode'])
                assert key not in self.raw;self.raw[key]=np.asarray(r['raw'],float)
                self.ranks[key]={m:np.asarray(v,float) for m,v in r['transforms'].items()}
                anchors=np.asarray(r['anchors'],float)
                if q in self.anchors:np.testing.assert_array_equal(self.anchors[q],anchors)
                else:self.anchors[q]=anchors
        assert len(self.raw)==1536 and len(self.anchors)==128
        self.maximum_base_recovery_disagreement=0.
        for key,values in self.raw.items():
            fold,vid,family,window,negative=key
            if family=='profile_only':continue
            policy=family.removeprefix('hybrid_');basekey=fold,vid,policy
            recovered=2*values-self.raw[fold,vid,'profile_only',window,negative]
            assert np.all(recovered>=-1e-12) and np.all(recovered<=1+1e-12)
            if basekey in self.base:
                error=float(np.max(abs(recovered-self.base[basekey])))
                assert error<=1e-12
                self.maximum_base_recovery_disagreement=max(self.maximum_base_recovery_disagreement,error)
            else:self.base[basekey]=recovered
        assert len(self.base)==256
        self.receipt=dict(source_run=run,protocol_sha256=sha(self.folder/'protocol.json'),curves_sha256=sha(self.folder/'calibration_curves.jsonl.gz'),maximum_base_recovery_disagreement=self.maximum_base_recovery_disagreement,scope='Algebraic recovery from stored50:50 mixtures;all128 fold/query curves retained. No query-label use,inference or fitted weights.')

    def score(self,fold,vid,spec):
        if spec['family']=='inherited':return self.base[fold,vid,spec['base_policy']]
        activity=self.raw[fold,vid,'profile_only',spec['profile_window_s'],spec['negative_mode']]
        weight=spec['profile_weight'];policy=spec['base_policy']
        return activity.copy() if policy is None else (1-weight)*self.base[fold,vid,policy]+weight*activity
