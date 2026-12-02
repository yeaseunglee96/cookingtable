"""Fixed joint activity/content metric;batch three weights before neighbor choice."""
import gzip
import itertools
import json
import subprocess
import numpy as np
from search import HERE,ROOT,sha,config_id
from content_profile_model import ContentProfiles


def joint_vectors(activity,content,weight):
    assert 0<=weight<=1 and activity.shape==content.shape
    return np.column_stack([np.sqrt(1-weight)*activity,np.sqrt(weight)*content])


def weighted_neighbors(qa,qb,ra,rb,weights,k=3):
    assert qa.shape==qb.shape and ra.shape==rb.shape and qa.shape[1]==ra.shape[1] and len(ra)>0
    assert k>=1 and all(0<=weight<=1 for weight in weights.values())
    count=min(k,len(ra));result={name:[] for name in weights};na=np.einsum('ij,ij->i',ra,ra);nb=np.einsum('ij,ij->i',rb,rb)
    for lo in range(0,len(qa),128):
        a=qa[lo:lo+128];b=qb[lo:lo+128]
        da=np.einsum('ij,ij->i',a,a)[:,None]+na[None,:]-2*a@ra.T
        db=np.einsum('ij,ij->i',b,b)[:,None]+nb[None,:]-2*b@rb.T
        for name,weight in weights.items():
            distance=(1-weight)*da+weight*db;chosen=np.partition(distance,count-1,axis=1)[:,:count]
            result[name].append(np.maximum(0,np.sort(chosen,axis=1)))
    return {name:np.concatenate(blocks) for name,blocks in result.items()}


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


class JointProfiles(ContentProfiles):
    def __init__(self,archive,cfg):
        parent=dict(cfg,representations=['legacy4','fixed4','assignment4','nearest4']);super().__init__(archive,parent)
        self.weights=cfg['joint_content_weights'];assert list(self.weights)==['joint25','joint50','joint75']
        for key in list(self.data):
            if key[1] not in ['legacy4','assignment4']:del self.data[key]
        for vid,window in itertools.product(self.times,[2,4]):
            for name,weight in self.weights.items():self.data[vid,name,window]=joint_vectors(self.data[vid,'legacy4',window],self.data[vid,'assignment4',window],weight)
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
        self.receipt.pop('dimensions');self.receipt.update(representations=cfg['representations'],dimensions_by_representation={name:136 if name in self.weights else 68 for name in cfg['representations']},joint_content_weights=self.weights,
            joint_transform='Concatenate sqrt(1-weight)*68 activity coordinates then sqrt(weight)*68 content coordinates;no further normalization.',
            distance_precision='float64 weighted component Gram distances before neighbor selection;equivalent to136-dimensional joint squared distance up to roundoff. Endpoints reuse committed W41 curves.',
            endpoint_curve_source_run=source.name,endpoint_source_git_blob=blob,endpoint_source_hashes={name:sha(source/name) for name in ['protocol.json','publication_validation.json','activity_exemplar_banks.json','reference_pools.json','directed_score_curves.jsonl.gz']})

    def pair(self,q,r,fold,rep,window,mode):
        if rep not in self.weights:return super().pair(q,r,fold,rep,window,mode)
        bank=self.banks[fold,r,window,mode];key=q,r,rep,window;nkey=key+(mode,fold if mode=='proposals' else -1)
        qa=self.data[q,'legacy4',window];qb=self.data[q,'assignment4',window];ra=self.data[r,'legacy4',window];rb=self.data[r,'assignment4',window]
        if key not in self.positive:
            indices=bank['positive_indices'];values=weighted_neighbors(qa,qb,ra[indices],rb[indices],self.weights)
            for name,array in values.items():self.positive[q,r,name,window]=array
        if nkey not in self.negative:
            indices=bank['background_indices'];values=weighted_neighbors(qa,qb,ra[indices],rb[indices],self.weights)
            for name,array in values.items():self.negative[(q,r,name,window,mode,fold if mode=='proposals' else -1)]=array
        return self.positive[key],self.negative[nkey]
