"""Separate scalar eligibility construction and Hungarian count verification."""
from pathlib import Path
import hashlib
import numpy as np
from verify_short_linear import read,sha,safe,matchn
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/raw_context_diagnostic_v1'

def peaks(t,s,valid,threshold,radius):
    candidates=[i for i in range(1,len(t)-1) if valid[i] and s[i]>=threshold and s[i]>s[i-1] and s[i]>=s[i+1]];chosen=[]
    for i in sorted(candidates,key=lambda j:(-float(s[j]),float(t[j]))):
        if all(abs(t[i]-t[j])>=radius-1e-9 for j in chosen):chosen.append(i)
    return [float(t[i]) for i in sorted(chosen)]

def main():
    assert read(P/'completion.json')['status']=='COMPLETE'
    p=read(P/'protocol.json')
    for group in ('source_sha256','input_sha256'):
        for path,d in p[group].items():assert sha(R/path)==d,path
    allocations=[a for a in read(H/'runs/allocation_v2/allocation.json') if a['allocation']!='test']
    guards={a['clip_sha256']:a for a in read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']}
    fm={a['id']:a for a in read(H/'runs/feature_verification_v1/feature_manifest.json')};receipts={x['id']:x for x in read(P/'receipts.json')};preds=read(P/'predictions.json');results=read(P/'results.json');keys=list(preds);counts={};opportunities=0
    with np.load(P/'CPU_scores.npz',allow_pickle=False) as scores:
        for a in allocations:
            id=a['clip_sha256'];assert sha(R/fm[id]['path'])==fm[id]['sha256'] and sha(R/a['project_path'])==a['project_sha256']
            project=read(R/a['project_path']);coverage=[]
            for l,r in sorted((x['start_s'],x['end_s']) for x in project['segments']):
                if coverage and l<=coverage[-1][1]+1e-9:coverage[-1][1]=max(r,coverage[-1][1])
                else:coverage.append([l,r])
            unknown=guards[id]['unknown_boundary_intervals_closed_s'];refs=sorted(set(float(x['at_s']) for x in guards[id]['boundary_candidates'] if 0<x['at_s']<a['duration_s'] and safe(x['at_s'],x['at_s'],coverage,unknown)))
            with np.load(R/fm[id]['path'],allow_pickle=False) as z:t=z['timestamps_s'].copy();s=z['support_intervals_s'].copy();v=z['difference_valid'].copy();e=z['embedding_valid'].copy()
            masks={k:[] for k in keys}
            for j in range(len(t)):
                point=bool(v[j]) and safe(*s[j],coverage,unknown);bounds=j>=11 and j+8<len(t)
                physical=bounds and bool(np.all(v[j-11:j+9]&e[j-11:j+9]))
                strict=point and bounds and bool(np.all(v[j-11:j+9])) and safe(t[j-11],t[j+8],coverage,unknown)
                for k,value in zip(keys,(strict,point and physical,point)):masks[k].append(value)
            for k in keys:
                m=np.array(masks[k],bool);rec=receipts[id]['masks'][k];assert hashlib.sha256(m.tobytes()).hexdigest()==rec['mask_sha256'] and int(m.sum())==rec['eligible_samples']
                proposal=peaks(t,scores[id+'_base'],m,.1,1.);idx=np.searchsorted(t,proposal);assert idx.tolist()==rec['proposal_indices']
                ms=np.full(len(t),-1.,np.float32);ms[idx]=scores[id+'_verifier'][idx];pred=peaks(t,ms,m,.25,3.);row=next(x for x in preds[k] if x['id']==id);assert pred==row['predictions']['mobile'] and refs==row['references']
                assert matchn(t[m].tolist(),refs,3)==rec['opportunity_matches_3s'];opportunities+=1
                for tol in (1,3,5):tp=matchn(pred,refs,tol);counts[(k,id,str(tol))]=[tp,len(pred)-tp,len(refs)-tp]
    for k in keys:
        for scope in ('all_development','train','validation'):
            ids=[a['clip_sha256'] for a in allocations if scope=='all_development' or a['allocation']==scope]
            for tol in ('1','3','5'):assert np.sum([counts[k,id,tol] for id in ids],axis=0).tolist()==[results[k][scope]['micro'][tol][x] for x in ('tp','fp','fn')]
    out=H/'runs/raw_context_diagnostic_verification_v1';out.mkdir(exist_ok=False)
    result={'status':'PASS','source_sha256':sha(Path(__file__)),'scalar_mask_checks':375,'proposal_final_peak_checks':375,'Hungarian_metric_checks':1125,'Hungarian_opportunity_checks':opportunities,'input_source_SHA_unchanged':True,'primary_changed':False,'selection':False,'historical4':False,'paid_calls':0,'limitation':'Checks cached saved scores and scalar mask/peaks/matching; not an independent encoder/checkpoint numerical replay.'}
    (out/'verification.json').write_text(__import__('json').dumps(result,indent=2)+'\n','utf-8');print(result)
if __name__=='__main__':main()
