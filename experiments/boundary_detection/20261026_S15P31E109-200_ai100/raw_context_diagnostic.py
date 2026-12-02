"""Frozen CPU diagnostic: annotation-context guard versus available cached input.

No fitting, selection, replacement of the primary benchmark, or historical-test reads.
"""
import argparse, json, platform, sys, time, traceback
from pathlib import Path
import numpy as np
import torch
import compare as c
H=c.H; R=c.R
KEYS=('full_annotation_context','known_label_raw_context','legacy_point_only')
FREEZE=H/'raw_context_diagnostic_freeze_v2.json'

def masks(t,s,v,e,meta):
    point=c.mask_for(t,s,v,meta,False)
    j=np.arange(len(t)); a=np.maximum(0,j-11); b=np.minimum(len(t)-1,j+8)
    bad=np.r_[0,np.cumsum(~(v&e))]
    physical=(j>=11)&(j+8<len(t))&((bad[b+1]-bad[a])==0)
    strict=c.mask_for(t,s,v,meta,True)
    raw=point&physical
    # All current caches must satisfy this. Do not silently change the control.
    assert np.all(~strict|raw)
    return dict(zip(KEYS,(strict,raw,point)))

def protocol():
    b,v,_=c.paths()
    sources=[Path(__file__),H/'compare.py',c.OLD/'ai50_model.py',c.OLD/'ai50_evaluate.py',c.LOCAL/'run.py',c.CONTEXT/'run.py',H/'verify_raw_context_diagnostic.py']
    inputs=[b,v,H/'comparison_freeze_v2.json',H/'runs/allocation_v2/allocation.json',H/'runs/feature_verification_v1/feature_manifest.json',R/'data/ai_training_100_20261021/boundary-supervision.json',H/'runs/frozen_compare_v2/results.json',H/'runs/frozen_compare_v2/predictions.json']
    return {'at':c.now(),'jira':'S15P31E109-200','source_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in sources},'input_sha256':{p.relative_to(R).as_posix():c.sha(p) for p in inputs},
      'scope':'125 development clips/96 originals; train106/77 + exposed validation19/19; historical test4 arrays/targets/scores excluded; final6 unknown',
      'label_policy':'AI100 explicitly approved AI references; preserve reviewed:false, labels, source splits, unknown intervals and weights; provenance is not a quality grade',
      'conditions':{'full_annotation_context':'Unchanged original common i-11..i+8 annotation coverage and closed-unknown guard, all difference_valid, bounds, point support guard.',
        'known_label_raw_context':'Point-support known-label/closed-unknown guard AND full raw i-11..i+8 bounds/difference_valid/embedding_valid. Long neighbor labels need not be known. Diagnostic only, not primary promotion.',
        'legacy_point_only':'Unchanged historical point-support guard and current difference_valid; may use padding or invalid neighboring inputs.'},
      'model':'Frozen TCN Head and MobileNet-derived Verifier; CPU eval/inference_mode, no fitting; same cache/checkpoints/normalization across masks',
      'policy':{'proposal_threshold':.1,'proposal_nms_s':1.,'verifier_threshold':.25,'final_nms_s':3.,'threshold_search':False,'selection':False,'promotion':False},
      'execution':'One base forward/clip; descriptors once; union of three proposal index sets -> one shared verifier forward/clip. Each mask keeps only its own proposal scores. No RGB decode/encoder/GPU/model API.',
      'metric':'Same 5008 point-valid references incl unsupported FNs; max-cardinality 1-to-1 ±1/3/5s. Opportunity max matches eligible timestamps at3s is support ceiling, not model quality.',
      'counts':{'previous_tracked_outer_conditions':121,'novel_mask_condition':1,'tracked_outer_total_after_run':122,'archived_mask_CPU_replay_controls':2,'inner_settings_unchanged':30},
      'budget':{'clips':125,'CPU_threads':4,'soft_wall_s':300,'STOP':'between clips','paid_calls':0},
      'control_drift':'Compare strict and point CPU prediction sets/counts to archived GPU/library-version results; report drift without threshold adjustment. Device and torch version confounded.'}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--freeze-only',action='store_true');args=ap.parse_args()
    if args.freeze_only:
        assert not FREEZE.exists();c.dump(FREEZE,protocol());print('Frozen source/protocol, no feature arrays or new scores read');return
    out=H/'runs/raw_context_diagnostic_v1';out.mkdir(exist_ok=False)
    try:
        p=c.read(FREEZE)
        for group in ('source_sha256','input_sha256'):
            for path,d in p[group].items():assert c.sha(R/path)==d,path
        c.dump(out/'protocol.json',p)
        allocations=[a for a in c.read(H/'runs/allocation_v2/allocation.json') if a['allocation']!='test'];assert len(allocations)==125
        fm={a['id']:a for a in c.read(H/'runs/feature_verification_v1/feature_manifest.json')}
        guards={a['clip_sha256']:a for a in c.read(R/'data/ai_training_100_20261021/boundary-supervision.json')['clips']}
        torch.set_num_threads(4);b,v,_=c.paths();ck=torch.load(b,map_location='cpu',weights_only=False);vc=torch.load(v,map_location='cpu',weights_only=False)
        base=c.NS['Head'](len(ck['mean']),ck['spec']).eval();base.load_state_dict(ck['state_dict'])
        verifier=c.NS['Verifier'](len(vc['mean']),32).eval();verifier.load_state_dict(vc['state_dict'])
        output={k:[] for k in KEYS};score_arrays={};receipts=[];started=time.perf_counter();cpu_start=time.process_time()
        for count,a in enumerate(allocations,1):
            if (H/'STOP').exists() or time.perf_counter()-started>300:raise InterruptedError('STOP/soft budget between clips')
            t0=time.perf_counter();id=a['clip_sha256'];fp=R/fm[id]['path'];assert c.sha(fp)==fm[id]['sha256']
            assert c.sha(R/a['project_path'])==a['project_sha256'];project=c.read(R/a['project_path']);assert all(s['reviewed'] is False for s in project['segments'])
            with np.load(fp,allow_pickle=False) as z:t=z['timestamps_s'].copy();diff=z['difference'].copy();v=z['difference_valid'].copy();evalid=z['embedding_valid'].copy();s=z['support_intervals_s'].copy();emb=z['embedding'].copy()
            g=guards[id];meta={'duration_s':a['duration_s'],'segments':project['segments'],'boundary_times_s':[b['at_s'] for b in g['boundary_candidates']],'unknown_intervals_closed_s':g['unknown_boundary_intervals_closed_s']}
            refs=c.NS['eligible_boundaries'](meta).tolist();short=c.NS['short_boundaries'](meta);mm=masks(t,s,v,evalid,meta)
            d=np.column_stack([diff,v]).astype(np.float32);dx=np.column_stack([d,np.r_[np.zeros_like(d[:1]),np.abs(np.diff(d,axis=0))]])
            e=emb/np.maximum(np.linalg.norm(emb,axis=1,keepdims=True),1e-8)
            item={'times':t,'features':{'difference':dx,'embedding':np.column_stack([e,np.r_[np.zeros_like(e[:1]),np.abs(np.diff(e,axis=0))]])},'support':s,'valid':v,'meta':meta}
            with torch.inference_mode():bscore=torch.sigmoid(base(torch.from_numpy(np.clip((dx-ck['mean'])/ck['std'],-10,10).T.copy())[None]))[0].numpy()
            proposals={k:np.searchsorted(t,c.NS['peaks'](t,bscore,m,.1,1.)) for k,m in mm.items()}
            indices=np.unique(np.concatenate(list(proposals.values()))).astype(np.int64)
            desc=c.NS['descriptors'](item,bscore,'embedding')[:,list(range(4))+list(range(4,12))+list(range(28,36))]
            scores=np.full(len(t),-1.,np.float32)
            with torch.inference_mode():
                if len(indices):scores[indices]=torch.sigmoid(verifier(torch.from_numpy(np.clip((desc[indices]-vc['mean'])/vc['std'],-10,10)))).numpy()
            score_arrays[id+'_base']=bscore;score_arrays[id+'_verifier']=scores
            rec={'id':id,'original':a['original_sha256'],'split':a['allocation'],'feature_path':fm[id]['path'],'feature_sha256':fm[id]['sha256'],'samples':len(t),'references':len(refs),'masks':{}}
            for k,m in mm.items():
                ms=np.full(len(t),-1.,np.float32);ms[proposals[k]]=scores[proposals[k]];pred=c.NS['peaks'](t,ms,m,.25,3.)
                output[k].append({'id':id,'original':a['original_sha256'],'split':a['allocation'],'references':refs,'short':short,'eligible_samples':int(m.sum()),'predictions':{'mobile':pred}})
                rec['masks'][k]={'eligible_samples':int(m.sum()),'mask_sha256':__import__('hashlib').sha256(m.tobytes()).hexdigest(),'proposal_indices':proposals[k].tolist(),'opportunity_matches_3s':len(c.NS['match_boundaries'](t[m].tolist(),refs,3))}
            rec['cache_to_predictions_s']=time.perf_counter()-t0;receipts.append(rec)
            c.dump(out/'progress.json',{'at':c.now(),'completed':count,'total':125})
            if count%10==0:print('CPU diagnostic',count,125,flush=True)
        assert sum(x['references'] for x in receipts)==5008
        results={k:{scope:c.metric([x for x in rows if scope=='all_development' or x['split']==scope],'mobile') for scope in ('all_development','train','validation')} for k,rows in output.items()}
        archived=c.read(H/'runs/frozen_compare_v2/predictions.json');drift={}
        for k,oldkey in [(KEYS[0],'strict'),(KEYS[2],'historical_point_sensitivity')]:
            old={x['id']:x for x in archived[oldkey]};drift[k]=[{'id':x['id'],'equal':x['predictions']['mobile']==old[x['id']]['predictions']['mobile'],'CPU_only':sorted(set(x['predictions']['mobile'])-set(old[x['id']]['predictions']['mobile'])),'archived_only':sorted(set(old[x['id']]['predictions']['mobile'])-set(x['predictions']['mobile']))} for x in output[k]]
        np.savez_compressed(out/'CPU_scores.npz',**score_arrays)
        for name,value in [('predictions.json',output),('results.json',results),('receipts.json',receipts),('archived_control_drift.json',drift)]:c.dump(out/name,value)
        assert not torch.cuda.is_initialized()
        c.dump(out/'completion.json',{'at':c.now(),'status':'COMPLETE','run_body_wall_s':time.perf_counter()-started,'run_body_process_CPU_s':time.process_time()-cpu_start,'timing_scope':'after checkpoint load; includes cached NPZ SHA/read/inference/masks/metrics/serialization; excludes imports/checkpoint deserialize/preflight SHA','python':sys.version,'torch':torch.__version__,'platform':platform.platform(),'GPU_initialized':False,'CPU_threads':4,'clips':125,'references':5008,'historical4_clips':0,'training':False,'selection':False,'primary_changed':False,'paid_calls':0})
        print(json.dumps({k:{s:r['micro']['3'] for s,r in rr.items()} for k,rr in results.items()},indent=2))
    except BaseException:
        c.dump(out/'failure.json',{'at':c.now(),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
