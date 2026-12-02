"""Nonparametric temporal-event nearest neighbors;no trained weights or encoder."""
import hashlib
import json
import numpy as np
from search import HERE,ROOT,sha
from temporal_boundary_inputs import TemporalBoundaryInputs
from temporal_boundary_banks import event_squared_distances,nearest_mean
from border_change_model import FrozenJointControls,mixture


def array_sha(x):return hashlib.sha256(np.asarray(x,dtype='<f8').tobytes()).hexdigest()


def ratio(positive,negative,epsilon):
    positive=np.asarray(positive,float);negative=np.asarray(negative,float)
    assert positive.shape==negative.shape and np.isfinite(positive).all() and np.isfinite(negative).all()
    assert np.all(positive>=0) and np.all(negative>=0) and epsilon>0
    total=positive+negative;neutral=total<=epsilon
    return np.divide(negative,total,out=np.full_like(total,.5),where=~neutral),int(neutral.sum())


class TemporalBoundaries:
    def __init__(self,archive,cfg):
        self.archive=archive;self.cfg=cfg
        assert cfg['neighbors']==3 and cfg['neutral_epsilon']==1e-12
        folder=HERE/'diagnostics'/cfg['preparation'];guard=json.loads((folder/'preparation_publication_validation.json').read_text())
        assert guard['status']=='passed_preparation_only' and not guard['detector_metrics_computed']
        assert all(sha(folder/n)==h for n,h in guard['hashes'].items())
        p=json.loads((folder/'protocol.json').read_text());assert all(sha(HERE/n)==h for n,h in p['source_hashes'].items())
        self.inputs=TemporalBoundaryInputs(archive);assert self.inputs.receipt==guard['input_receipt']==p['input_receipt']
        rows=json.loads((folder/'descriptor_checks.json').read_text())
        self.checked={(r['fold'],r['video_id'],r['view'],r['half_width_s'],r['role']):r for r in rows};assert len(self.checked)==2016
        self.controls=FrozenJointControls(archive,cfg);self.expected=self.controls.expected
        assert self.inputs.references==self.controls.old.references
        self.receipt=dict(**self.controls.receipt,temporal_inputs=self.inputs.receipt,
            preparation_publication_sha256=sha(folder/'preparation_publication_validation.json'),descriptor_checks_sha256=sha(folder/'descriptor_checks.json'))
        self.pool_key=None;self.pool={};self.records={};self.cues={}

    def resolved(self,fold,spec):return self.controls.resolved(fold,spec)

    def prepare_pool(self,fold,view,window):
        key=fold,view,window
        if self.pool_key!=key:
            self.pool_key=key;self.pool={}
            for f,vid in sorted(self.inputs.banks):
                if f!=fold:continue
                record=self.inputs.bank_features(fold,vid,view,window)
                assert array_sha(record['values'])==self.checked[fold,vid,view,window,'bank']['values_sha256']
                self.pool[vid]=record

    def curve(self,fold,vid,view,window):
        key=fold,vid,view,window
        if key in self.records:return self.records[key]
        self.prepare_pool(fold,view,window)
        q=self.inputs.query_features(fold,vid,view,window)
        assert array_sha(q)==self.checked[fold,vid,view,window,'query']['values_sha256']
        parts=[];positive=[];augmented=[];eventids=[];negative={m:[] for m in self.cfg['negative_modes']}
        start=eventcount=0;refs=[];reference_hashes={}
        for ref,bank in self.inputs.pool_banks(fold,vid):
            record=self.pool[ref];parts.append(record['values']);refs.append(ref)
            reference_hashes[ref]=self.checked[fold,ref,view,window,'bank']['values_sha256']
            positive.extend((record['positive_indices']+start).tolist());augmented.extend((record['augmented_indices']+start).tolist())
            eventids.extend((record['augmented_event_index']+eventcount).tolist())
            for mode in negative:negative[mode].extend((record['negative_indices'][mode]+start).tolist())
            start+=len(record['values']);eventcount+=len(bank['positive_times'])
        templates=np.concatenate(parts);assert eventcount==len(positive) and all(len(x)>0 for x in negative.values())
        distances=event_squared_distances(q,templates,np.arange(len(templates)),len(templates))
        ids=np.asarray(eventids,int);assert np.all(np.diff(ids)>=0) and np.array_equal(np.unique(ids),np.arange(eventcount))
        starts=np.r_[0,np.flatnonzero(np.diff(ids))+1]
        means=dict(p_exact=nearest_mean(distances[:,positive],3),
                   p_augmented=nearest_mean(np.minimum.reduceat(distances[:,augmented],starts,axis=1),3),
                   n_uniform=nearest_mean(distances[:,negative['uniform']],3),
                   n_proposals=nearest_mean(distances[:,negative['proposals']],3))
        neutral={}
        for pm in self.cfg['positive_modes']:
            for nm in self.cfg['negative_modes']:
                score,count=ratio(means['p_'+pm],means['n_'+nm],self.cfg['neutral_epsilon'])
                assert np.isfinite(score).all() and np.all((score>=0)&(score<=1))
                self.cues[fold,vid,view,window,pm,nm]=score;neutral[pm+'/'+nm]=count
        record=dict(outer_fold=fold,video_id=vid,view=view,half_width_s=window,
            anchors_sha256=array_sha(self.archive.anchors[fold,vid]),query_descriptor_sha256=array_sha(q),
            reference_videos=refs,reference_descriptor_hashes=reference_hashes,reference_events=eventcount,
            augmented_samples=len(augmented),negative_samples={m:len(x) for m,x in negative.items()},
            neutral_counts=neutral,**means)
        self.records[key]=record
        return record

    def prepare_fold(self,fold,items):
        # Bound memory to one representation's banks;retain only small score curves.
        for view in self.cfg['views']:
            for window in self.cfg['half_widths_s']:
                self.prepare_pool(fold,view,window)
                for item in items:self.curve(fold,item['id'],view,window)

    def score(self,fold,vid,spec):
        if spec['family'] in ['frozen_joint75','regrid_joint75']:return self.controls.score(fold,vid,spec)
        assert spec['family']=='temporal_boundary'
        self.curve(fold,vid,spec['view'],spec['half_width_s'])
        cue=self.cues[fold,vid,spec['view'],spec['half_width_s'],spec['positive_mode'],spec['negative_mode']]
        base=None if spec['base_objective'] is None else self.controls.score(fold,vid,dict(family='frozen_joint75',base_objective=spec['base_objective']))
        return mixture(base,cue,spec['cue_weight'])

    def feature_inputs_unchanged(self):
        r=self.inputs.receipt;folder=HERE/'feature_sets'/r['temporal_feature_set'];parent=HERE/'feature_sets'/r['parent_feature_set']
        return (sha(folder/'publication_validation.json')==r['temporal_publication_sha256']
            and all(sha(folder/n)==h for n,h in r['temporal_metadata_hashes'].items())
            and sha(parent/'publication_validation.json')==r['parent_publication_sha256']
            and all(sha(parent/n)==h for n,h in r['parent_metadata_hashes'].items())
            and all(sha(ROOT/x['source'])==x['sha256'] for x in r['parent_records'].values())
            and all(sha(ROOT/x['source'])==x['sha256'] for x in r['temporal_records'].values()))
