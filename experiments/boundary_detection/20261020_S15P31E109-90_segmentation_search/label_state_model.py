"""Unfitted CLIP text-state decoding with outer/group-excluded label vocabulary."""
import itertools
import json
import numpy as np
from scipy.ndimage import gaussian_filter1d
from search import HERE,ROOT,SNAPSHOT,base,sha,config_id,refine
from state_decode import decode


def configurations(cfg):
    result={}
    for run,objective in itertools.product(cfg['control_runs'],['boundary_f1','interval_iou']):
        spec=dict(family='inherited',source_run=run,source_objective=objective);result[config_id(spec)]=spec
    for vocab,cal,smooth,minimum,penalty,radius in itertools.product(cfg['vocabularies'],cfg['calibration'],cfg['smoothing_s'],cfg['minimum_state_s'],cfg['switch_penalties'],cfg['refine_radius_s']):
        spec=dict(family='clip_label_text_state_dp',vocabulary=vocab,calibration=cal,smoothing_s=smooth,minimum_s=minimum,switch_penalty=penalty,refine_radius_s=radius,offset_s=0)
        result[config_id(spec)]=spec
    assert len(result)==cfg['expected_configurations']==100
    return result


def path_key(fold,vid,spec):
    return fold,vid,spec['vocabulary'],spec['calibration'],spec['smoothing_s'],spec['minimum_s'],spec['switch_penalty']


class LabelStates:
    def __init__(self,cfg,protocol):
        self.cfg=cfg;self.items={item['id']:item for item in protocol['inputs']};self.raw={};self.hsv={};self.paths={};self.computations=0
        folder=HERE/'feature_sets'/cfg['text_feature_set'];validation=json.loads((folder/'validation.json').read_text())
        independent=json.loads((folder/'independent_validation.json').read_text());assert validation['status']==independent['status']=='passed'
        assert all(sha(folder/n)==digest for n,digest in independent['inputs'].items())
        source=json.loads((folder/'protocol.json').read_text());assert source['inputs']==protocol['inputs'] and source['fold_by_video']==protocol['fold_by_video']
        manifest=json.loads((folder/'vocabulary_pools.json').read_text());self.pools={(p['outer_fold'],p['query_video']):p for p in manifest['pools']};assert len(self.pools)==128
        labels=np.load(ROOT/validation['feature_source'])['labels']
        generic_folder=HERE/'feature_sets'/cfg['generic_text_feature_set'];generic_validation=json.loads((generic_folder/'validation.json').read_text())
        assert sha(ROOT/generic_validation['feature_source'])==generic_validation['feature_sha256']
        generic=np.load(ROOT/generic_validation['feature_source'])['features'];assert generic.shape==(22,512)
        self.label_texts=manifest['labels'];self.generic_texts=json.loads((generic_folder/'protocol.json').read_text())['actions']
        image_folder=HERE/'feature_sets'/cfg['feature_set'];images=json.loads((image_folder/'receipts.json').read_text())
        old=json.loads((SNAPSHOT/'feature_receipts.json').read_text());records={}
        for vid,item in self.items.items():
            record=images[vid];assert sha(ROOT/record['source'])==record['sha256'];image=np.load(ROOT/record['source'])['clip']
            self.raw[vid,'generic22']=image@generic.T;self.raw[vid,'training_labels']=image@labels.T
            original=old[vid];assert sha(ROOT/original['source'])==original['sha256'];self.hsv[vid]=base.signals(dict(np.load(ROOT/original['source'])))['hsv_full']
            assert len(image)==len(self.hsv[vid]);records[vid]=dict(image_source=record['source'],image_sha256=record['sha256'],hsv_source=original['source'],hsv_sha256=original['sha256'],samples=len(image))
        self.receipt=dict(text_cache=folder.name,text_hashes={n:sha(folder/n) for n in ['protocol.json','validation.json','independent_validation.json','vocabulary_pools.json','text_features.npz']},
                          generic_feature_source=generic_validation['feature_source'],generic_feature_sha256=generic_validation['feature_sha256'],records=records,
                          scope='Original generic22 vectors used exactly;new label vectors accessed only by admissible query indices. Offline full-video median/smoothing;no query labels/counts or fitted head.')

    def emissions(self,fold,vid,spec):
        vocab=spec['vocabulary'];x=self.raw[vid,vocab]
        if vocab=='training_labels':x=x[:,self.pools[fold,vid]['label_indices']]
        x=x.copy()
        if spec['calibration']=='video_class_centered':x-=np.median(x,axis=0)
        if spec['smoothing_s']:x=gaussian_filter1d(x,sigma=spec['smoothing_s']*2,axis=0)
        return x

    def path(self,fold,vid,spec):
        key=path_key(-1 if spec['vocabulary']=='generic22' else fold,vid,spec)
        if key not in self.paths:
            emissions=self.emissions(fold,vid,spec);states=decode(emissions,spec['switch_penalty'],round(spec['minimum_s']*2));edges=np.r_[0,np.flatnonzero(np.diff(states))+1,len(states)]
            self.paths[key]=dict(edges=edges.tolist(),state_local_ids=states[edges[:-1]].astype(int).tolist(),
                                 objective=float(emissions[np.arange(len(states)),states].sum(dtype=np.float64)-spec['switch_penalty']*(len(edges)-2)))
            self.computations+=1
        return self.paths[key]

    def predict(self,fold,vid,spec):
        record=self.path(fold,vid,spec);duration=self.items[vid]['duration_s'];cuts=np.asarray(record['edges'][1:-1])/2
        pred=refine(cuts,self.hsv[vid],spec['refine_radius_s'],duration)+spec['offset_s']
        return np.unique(pred[(pred>0)&(pred<duration)])
