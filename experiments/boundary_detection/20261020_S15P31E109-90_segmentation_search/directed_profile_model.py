"""Fixed exemplar distance scores for4/6/10-channel ordered activity patterns."""
import itertools
import json
import numpy as np
from search import HERE,ROOT,sha,config_id
from context_neighbor_pool import nearest_k_squared
from activity_fusion import profile_ratio


def configurations(cfg):
    result={}
    for run,objective in itertools.product(cfg['control_runs'],['boundary_f1','interval_iou']):
        s=dict(family='inherited',source_run=run,source_objective=objective);result[config_id(s)]=s
    choices=[('profile_only',None,1.)]+[('hybrid_'+p,p,w) for p,w in itertools.product(['boundary_f1','interval_iou'],cfg['hybrid_profile_weights'])]
    for (family,policy,weight),rep,window,negative,floor,spacing,cap in itertools.product(choices,cfg['representations'],cfg['profile_windows_s'],cfg['negative_modes'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']):
        s=dict(family=family,base_policy=policy,profile_weight=weight,representation=rep,profile_window_s=window,negative_mode=negative,score_floor=floor,spacing_s=spacing,cap_per_min=cap)
        ident=config_id(s);assert ident not in result;result[ident]=s
    assert len(result)==cfg['expected_configurations']==2020
    return result


class DirectedProfiles:
    def __init__(self,archive,cfg):
        self.archive=archive;self.data={};self.times={};self.positive={};self.negative={};self.curves={}
        source=archive.folder;self.bank_records=json.loads((source/'activity_exemplar_banks.json').read_text())
        self.banks={(r['outer_fold'],r['video_id'],r['profile_window_s'],r['negative_mode']):r for r in self.bank_records};assert len(self.banks)==512
        self.reference_records=json.loads((source/'reference_pools.json').read_text());self.references={(r['outer_fold'],r['query_video']):r['reference_videos'] for r in self.reference_records};assert len(self.references)==128
        folder=HERE/'feature_sets'/cfg['directed_feature_set'];old=HERE/'feature_sets'/cfg['legacy_feature_set']
        assert json.loads((folder/'independent_cache_validation.json').read_text())['status']=='passed'
        records=json.loads((folder/'receipts.json').read_text());legacy=json.loads((old/'receipts.json').read_text())
        assert set(records)==set(legacy)=={i['id'] for i in archive.protocol['inputs']}
        self.receipt=dict(feature_set=folder.name,legacy_feature_set=old.name,protocol_sha256=sha(folder/'protocol.json'),receipts_sha256=sha(folder/'receipts.json'),independent_validation_sha256=sha(folder/'independent_cache_validation.json'),legacy_receipts_sha256=sha(old/'receipts.json'),records=records,legacy_records=legacy,distance_precision='float64 for all3 representations,including recomputed legacy4;not bit-identical to archived float32 legacy distances')
        for vid,r in records.items():
            assert sha(ROOT/r['source'])==r['sha256'] and sha(ROOT/legacy[vid]['source'])==legacy[vid]['sha256']
            with np.load(ROOT/r['source']) as c:
                self.times[vid]=c['times'].copy()
                for rep in ['radial6','direction10']:
                    for window in [2,4]:self.data[vid,rep,window]=c[f'{rep}_w{window}'].astype(np.float64)
            with np.load(ROOT/legacy[vid]['source']) as c:
                np.testing.assert_array_equal(c['times'],self.times[vid])
                for window in [2,4]:self.data[vid,'legacy4',window]=c[f'profile_w{window}'].astype(np.float64)

    def pair(self,q,r,fold,rep,window,mode):
        bank=self.banks[fold,r,window,mode];key=q,r,rep,window;nkey=key+(mode,fold if mode=='proposals' else -1)
        if key not in self.positive:self.positive[key]=nearest_k_squared(self.data[q,rep,window],self.data[r,rep,window][bank['positive_indices']],3)
        if nkey not in self.negative:self.negative[nkey]=nearest_k_squared(self.data[q,rep,window],self.data[r,rep,window][bank['background_indices']],3)
        return self.positive[key],self.negative[nkey]

    def query(self,fold,vid,rep,window,mode):
        key=fold,vid,rep,window,mode
        if key not in self.curves:
            native,neutral=profile_ratio([self.pair(vid,r,fold,rep,window,mode) for r in self.references[fold,vid]],3,1e-12)
            candidate=np.interp(self.archive.anchors[fold,vid],self.times[vid],native)
            self.curves[key]=dict(native=native,candidate=candidate,neutral_frames=neutral)
        return self.curves[key]

    def score(self,fold,vid,spec):
        activity=self.query(fold,vid,spec['representation'],spec['profile_window_s'],spec['negative_mode'])['candidate'];weight=spec['profile_weight'];policy=spec['base_policy']
        return activity if policy is None else (1-weight)*self.archive.base[fold,vid,policy]+weight*activity
