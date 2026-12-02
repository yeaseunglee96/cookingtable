"""Fuse already verified activity/content scores after independent neighbor choice."""
import gzip
import itertools
import json
import subprocess
import numpy as np
from search import HERE,ROOT,sha,config_id
from content_profile_model import ContentProfiles


def fuse_native(activity,content,operator):
    assert activity.shape==content.shape and np.isfinite(activity).all() and np.isfinite(content).all()
    assert np.all((activity>=0)&(activity<=1)) and np.all((content>=0)&(content<=1))
    if operator=='mean':return .5*activity+.5*content
    if operator=='maximum':return np.maximum(activity,content)
    if operator=='minimum':return np.minimum(activity,content)
    raise ValueError('Unknown fixed fusion operator')


def configurations(cfg):
    result={}
    for run,objective in itertools.product(cfg['control_runs'],['boundary_f1','interval_iou']):
        spec=dict(family='inherited',source_run=run,source_objective=objective);result[config_id(spec)]=spec
    choices=[('profile_only',None,1.)]+[('hybrid_'+p,p,w) for p,w in itertools.product(['boundary_f1','interval_iou'],cfg['hybrid_profile_weights'])]
    for (family,policy,weight),rep,window,negative,floor,spacing,cap in itertools.product(choices,cfg['representations'],cfg['profile_windows_s'],cfg['negative_modes'],cfg['floors'],cfg['spacing_s'],cfg['cap_per_min']):
        spec=dict(family=family,base_policy=policy,profile_weight=weight,representation=rep,profile_window_s=window,negative_mode=negative,score_floor=floor,spacing_s=spacing,cap_per_min=cap)
        ident=config_id(spec);assert ident not in result;result[ident]=spec
    assert len(result)==cfg['expected_configurations']==3364
    return result


class LateProfiles(ContentProfiles):
    def __init__(self,archive,cfg):
        parent=dict(cfg,representations=['legacy4','fixed4','assignment4','nearest4']);super().__init__(archive,parent)
        self.operators=cfg['late_profile_fusion'];assert self.operators=={'late50':'mean','either':'maximum','both':'minimum'}
        source=HERE/'runs'/cfg['endpoint_curve_source_run'];protocol=json.loads((source/'protocol.json').read_text())
        assert json.loads((source/'publication_validation.json').read_text())['status']=='passed'
        assert protocol['inputs']==archive.protocol['inputs'] and protocol['fold_by_video']==archive.protocol['fold_by_video']
        assert json.loads((source/'activity_exemplar_banks.json').read_text())==self.bank_records and json.loads((source/'reference_pools.json').read_text())==self.reference_records
        path=source/'directed_score_curves.jsonl.gz';relative=path.relative_to(ROOT).as_posix();blob=subprocess.check_output(['git','rev-parse','HEAD:'+relative],cwd=ROOT,text=True).strip();assert blob==subprocess.check_output(['git','hash-object','--no-filters',relative],cwd=ROOT,text=True).strip()
        checked=0
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line)
                if row['representation'] not in ['legacy4','assignment4']:continue
                key=row['outer_fold'],row['video_id'],row['representation'],row['profile_window_s'],row['negative_mode']
                value=dict(native=np.asarray(row['native_scores']),candidate=np.asarray(row['candidate_scores']),neutral_frames=row['neutral_frames'])
                if key in self.curves:
                    np.testing.assert_array_equal(self.curves[key]['native'],value['native']);np.testing.assert_array_equal(self.curves[key]['candidate'],value['candidate']);assert self.curves[key]['neutral_frames']==value['neutral_frames']
                else:self.curves[key]=value
                checked+=1
        assert checked==len(self.curves)==1024
        self.receipt.update(representations=cfg['representations'],late_profile_fusion=self.operators,
            fusion_stage='Fixed mean/maximum/minimum of native endpoint probability ratios after each representation chooses its own nearest positive/background exemplars;then linear interpolation to candidates.',
            neutral_frames_definition='Endpoint counts unchanged;fused count is number of positions where BOTH endpoints equal exactly0.5,not a newly measured distance degeneracy count.',
            endpoint_curve_source_run=source.name,endpoint_source_git_blob=blob,endpoint_source_hashes={name:sha(source/name) for name in ['protocol.json','publication_validation.json','activity_exemplar_banks.json','reference_pools.json','directed_score_curves.jsonl.gz']})

    def query(self,fold,vid,rep,window,mode):
        key=fold,vid,rep,window,mode
        if key not in self.curves:
            assert rep in self.operators
            a=self.curves[fold,vid,'legacy4',window,mode]['native'];b=self.curves[fold,vid,'assignment4',window,mode]['native']
            native=fuse_native(a,b,self.operators[rep]);candidate=np.interp(self.archive.anchors[fold,vid],self.times[vid],native)
            self.curves[key]=dict(native=native,candidate=candidate,neutral_frames=int(np.sum((a==.5)&(b==.5))))
        return self.curves[key]
