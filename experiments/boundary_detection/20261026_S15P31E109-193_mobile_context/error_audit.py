"""Reachability of each missed reference through fixed cascade stages.

Categories explain where a nearby candidate disappeared, not human error causes.
One-to-one ceilings are also reported; independent reachability is not additive TP.
"""
import importlib.util
from pathlib import Path
import shutil
import numpy as np
import torch

H=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('audit_parent',H/'run.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p,c=m.p,m.c


def main():
    out=H/'runs/error_audit_v1';out.mkdir(exist_ok=False)
    shutil.copyfile(__file__,out/'source.py')
    torch.set_num_threads(4)
    train,tune,dev,inputs,groups=p.load_data()
    for i in dev:
        e=p.am.load_features(p.DATA,i['meta'])['embedding'].astype(np.float32)
        e/=np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
        i['features']['embedding']=np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])
    parent=H/'runs/mobile_v1';r=p.read(parent/'results.json')['rows'];best=next(x for x in r if x['id']==p.read(parent/'selection_freeze.json')['best'])
    m.CURRENT_WINDOW=best['window'];c.descriptors=m.compact_descriptor
    ck=torch.load(p.H/'runs/night_v1/trials/trial001/checkpoint.pt',map_location='cpu',weights_only=False)
    spec=p.read(p.H/'runs/night_v1/results.json')['rows'][0]['spec']
    base=p.Head(len(ck['mean']),spec).cuda();base.load_state_dict(ck['state_dict'])
    stage1,_=p.predict(base,dev,p.matrices(dev,'difference'),ck['mean'],ck['std'],repeats=1)
    vf=parent/best['model_dir']/'step0800.pt'
    v=torch.load(vf,map_location='cpu',weights_only=False)
    model=c.Verifier(len(v['mean']),32).cuda();model.load_state_dict(v['state_dict'])
    cfg=p.read(m.CONTEXT/'config.yaml')
    scores,_=c.verifier_predict(model,dev,stage1,'embedding',v['mean'],v['std'],cfg,best['combine'])
    threshold=best['selection']['threshold'];nms=best['selection']['nms_s']
    report=p.metric(dev,scores,threshold,nms)
    expected=p.read(parent/'exposed_development.json')['candidate']
    assert report['micro']==expected['micro']
    assert [x['predictions_s'] for x in report['per_clip']]==[x['predictions_s'] for x in expected['per_clip']]
    misses=[];false_positives=[];per_clip=[];counts={};ceilings={k:0 for k in ['proposal','threshold','local_peak','final']}
    for i,row in zip(dev,report['per_clip']):
        idx=c.proposal_indices(i,stage1[i['id']],cfg)
        raw=i['times'][idx].tolist()
        passed=i['times'][idx[scores[i['id']][idx]>=threshold]].tolist()
        local=p.ev.peaks(i['times'],scores[i['id']],i['mask'],threshold,0.)
        final=row['predictions_s']
        stages={'proposal':raw,'threshold':passed,'local_peak':local,'final':final}
        for key,values in stages.items():ceilings[key]+=len(p.ev.match_boundaries(values,i['bounds'],3))
        offset=float(i['meta'].get('original_time_offset_s',0.))
        def near(values,t):return [float(x) for x in values if abs(x-t)<=3]
        clip_counts={}
        for t in row['missed_s']:
            if near(final,t):cause='one_to_one_matching_competition'
            elif near(local,t):cause='nms_removed_nearby_candidate'
            elif near(passed,t):cause='local_peak_removed_nearby_candidate'
            elif near(raw,t):cause='verifier_threshold_rejected_nearby_candidate'
            else:cause='no_proposal_within_3s'
            counts[cause]=counts.get(cause,0)+1;clip_counts[cause]=clip_counts.get(cause,0)+1
            closest=sorted(idx,key=lambda k:(abs(i['times'][k]-t),float(i['times'][k])))[:3]
            misses.append({'id':i['id'],'original':i['original'],'clip_time_s':float(t),'original_time_s':float(t+offset),
                           'category':cause,'source_group':i['collection'],
                           'nearest_candidates':[{'sample_index':int(k),'clip_time_s':float(i['times'][k]),
                                                  'original_time_s':float(i['times'][k]+offset),
                                                  'stage1_score':float(stage1[i['id']][k]),'verifier_score':float(scores[i['id']][k])} for k in closest],
                           'media_path':str(i['media'].relative_to(p.R))})
        for t in row['false_positives_s']:
            distance=min((abs(t-r) for r in i['bounds']),default=float('inf'))
            false_positives.append({'id':i['id'],'original':i['original'],'clip_time_s':float(t),'original_time_s':float(t+offset),
                                    'nearest_reference_distance_s':float(distance),'reference_status':'unreviewed_ai_only',
                                    'verifier_score':float(scores[i['id']][int(np.searchsorted(i['times'],t))]),
                                    'category':'near_reference_matching_competition' if distance<=3 else ('timing_3_to_5s' if distance<=5 else 'unmatched_ai_reference_needs_review'),
                                    'media_path':str(i['media'].relative_to(p.R))})
        per_clip.append({'id':i['id'],'original':i['original'],'source_group':i['collection'],'metrics':row['metrics'],
                         'counts':{k:len(v) for k,v in stages.items()},'miss_reachability':clip_counts,
                         'original_time_offset_s':offset})
    assert sum(counts.values())==report['micro']['3']['fn']
    summary={'at':p.now(),'scope':'previously exposed AI-only development16 diagnostic; fixed MobileNet m001; no training/tuning',
             'matching':'same deterministic maximum-cardinality one-to-one ±3s',
             'miss_reachability':counts,'matched_tp_ceiling_by_stage':ceilings,'references':report['micro']['3']['tp']+report['micro']['3']['fn'],
             'precision_recall':report['micro'],'per_clip':per_clip,
             'limitations':'Reachability partition is conditional on deterministic final matching; it does not prove a causal failure or human label correctness. Stage ceilings use independent matching and are not disjoint losses.',
             'code_sha256':p.sha(__file__),'parent_protocol_sha256':p.sha(parent/'protocol.json'),'checkpoint_sha256':p.sha(vf),
             'parent_quality_exact':True,'direct_api_calls':0,'runpod_calls':0}
    p.dump(out/'summary.json',summary);p.dump(out/'missed_cases.json',misses);p.dump(out/'false_positive_cases.json',false_positives)
    np.savez_compressed(out/'scores.npz',**scores)
    print({'misses':counts,'ceilings':ceilings,'metrics':report['micro']['3']},flush=True)


if __name__=='__main__':main()
