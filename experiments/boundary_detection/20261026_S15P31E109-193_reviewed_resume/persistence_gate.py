"""Case-driven, finite6-rule gates on rescue additions; all original predictions stay."""
import argparse
from pathlib import Path
import shutil
import traceback
import numpy as np
import run as core

def signal(i,t,z):
    times=i['times'];pre=np.flatnonzero((times>=t-6)&(times<=t-3));post=np.flatnonzero((times>=t+3)&(times<=t+6))
    full=core.NS['interval_mask'](np.array([[t-6,t+6]]),i['meta'])[0]
    valid=bool(len(pre)>=3 and len(post)>=3 and full and i['mask'][pre].all() and i['mask'][post].all())
    if not valid:return {'valid':False,'persistent_cosine_distance':None,'motion_regime_change':None}
    e=z['embedding'].astype(np.float64);e/=np.maximum(np.linalg.norm(e,axis=1,keepdims=True),1e-8)
    a=e[pre].mean(0);b=e[post].mean(0)
    persistence=float(1-np.dot(a,b)/max(np.linalg.norm(a)*np.linalg.norm(b),1e-8))
    activity=np.linalg.norm(z['difference'].astype(np.float64),axis=1)
    before=float(np.median(activity[pre]));after=float(np.median(activity[post]))
    motion=abs(after-before)/max(after+before,1e-8)
    return {'valid':True,'persistent_cosine_distance':persistence,'motion_regime_change':motion,
            'pre_activity_median':before,'post_activity_median':after,'pre_indices':pre.tolist(),'post_indices':post.tolist()}

def main(out):
    parent=core.H/'runs/paper_rescue_v1';visual=core.H/'runs/case_diagnostic_v1/visual_review.json'
    assert core.read(parent/'completion.json')['status']=='COMPLETE';assert core.read(visual)['visual_cases']==22
    gates=[{'kind':'persistence','q':q} for q in (.25,.5,.75)]+[{'kind':'motion','q':q} for q in (.5,.75)]+[{'kind':'either','q':.5}]
    protocol={'at':core.now(),'jira':'S15P31E109-193','schema_version':'1.0','method_version':'delayed_persistence_motion_gate_v1',
        'source_sha256':core.sha(__file__),'parent':'runs/paper_rescue_v1','parent_result_sha256':core.sha(parent/'results.json'),
        'case_evidence_sha256':core.sha(visual),
        'hypothesis':'After short utensil motion, appearance may return while material/state changes or sustained motion regime differences persist. Some sampled true stirring onsets show no material addition, so test appearance and motion OR rather than suppressing all motion.',
        'sources':[{'title':'Rethinking the Architecture Design for Efficient Generic Event Boundary Detection','authors':['Ziwei Zheng','Zechuan Zhang','Yulin Wang','Shiji Song','Gao Huang','Le Yang'],'year':2024,
                    'url':'https://arxiv.org/html/2407.12622v1','read_scope':'abstract,2.1 training settings,2.2.2,2.2.3,selected2.3; no official code run','use':'motivation for complementary temporal difference and appearance cues only; not DiffMixer architecture reproduction'},
                   {'title':"What's in the Flow? Exploiting Temporal Motion Cues for Unsupervised Generic Event Boundary Detection",'year':2024,'url':'https://arxiv.org/html/2404.18935v1','read_scope':'abstract,3.2 optical flow normalization,3.3 temporal refinement','use':'motion cue motivation; cached45-difference norm is not dense/sparse optical flow and this is not FlowGEBD reproduction'}],
        'features':'fixed cached unit MobileNet embedding; delayed pre t-6..t-3/post t+3..t+6 cosine mean distance; absolute change in median45-difference-L2 activity divided by sum',
        'context':'both intervals minimum3observations, full12s support covered by reviewed intervals, exclude unobserved context; original refs286 unchanged',
        'gates':gates,'budget':'6gates+ungated fallback x6source folds, no new media extraction/training/encoder/provider calls',
        'outer_policy':'reuse that outer fold parent parser config chosen without outer labels; reconstruct fit/held from same parser config, never tune on parent OOF fit predictions from other outer splits',
        'threshold_policy':'quantiles estimated only on valid outer-fit added candidates, no reference labels for quantile calculation',
        'selection':'fit precision >= ungated fitP +.02 and fit recall >= fixedMobile fitR; among feasible choose precision then F1 then recall and stable order; otherwise ungated fallback',
        'falsification':'pooled held precision must improve by at least.02 vs ungated while held recall >= fixedMobile; otherwise hypothesis not supported, report all outcomes and stop finite sweep',
        'exposure':'all already exposed development16, case observations add exposure; not independent final evaluation','promotion_allowed':False,'final_test_opened':False,'api_calls':0,'runpod_calls':0}
    core.dump(out/'protocol.json',protocol);(out/'source').mkdir();shutil.copyfile(__file__,out/'source'/'persistence_gate.py');shutil.copyfile(core.__file__,out/'source'/'run.py')
    items,frozen=core.load(out,True)
    base=core.read(core.H/'runs/diagnostic_v3/baseline_replay.json')['mobile'];bp={i['id']:i['predictions_s'] for i in base['per_clip']}
    parent_result=core.read(parent/'results.json');all_preds=core.read(core.H/'runs/paper_rtp_v1/all_candidate_predictions.json')
    data={}
    for i in items:
        with np.load(core.FROZEN/'features'/(i['id']+'.npz')) as z:data[i['id']]={k:z[k].copy() for k in ('embedding','difference')}
    signals={};folds=[];combined=[]
    for n,f in enumerate(parent_result['folds']):
        cfg=f['selected'];assert cfg.get('parser')!='baseline_fallback','parent selected fallback requires no additions'
        pred=next(x['result'] for x in all_preds if x['config']==cfg);rp={i['id']:i['predictions_s'] for i in pred['per_clip']}
        addition={i['id']:[t for t in rp[i['id']] if all(abs(t-b)>3 for b in bp[i['id']])] for i in items}
        for i in items:
            for t in addition[i['id']]:signals[(i['id'],t)]=signal(i,t,data[i['id']])
        fit=[i for i in items if i['id'] in f['fit_ids']];held=[i for i in items if i['id'] in f['held_ids']]
        pool=[signals[(i['id'],t)] for i in fit for t in addition[i['id']] if signals[(i['id'],t)]['valid']]
        def evaluate_gate(gate):
            threshold=None
            if gate and pool:
                threshold={k:float(np.quantile([s[k] for s in pool],gate['q'])) for k in ('persistent_cosine_distance','motion_regime_change')}
            scored=[];receipts=[]
            for i in items:
                kept=[]
                for t in addition[i['id']]:
                    s=signals[(i['id'],t)]
                    if gate is None:keep=True
                    elif not s['valid'] or threshold is None:keep=False
                    else:
                        a=s['persistent_cosine_distance']>=threshold['persistent_cosine_distance'];b=s['motion_regime_change']>=threshold['motion_regime_change']
                        keep=a if gate['kind']=='persistence' else b if gate['kind']=='motion' else a or b
                    receipts.append({'id':i['id'],'time_s':t,'signal':s,'keep':bool(keep)})
                    if keep:kept.append(t)
                ys=np.full(len(i['times']),-1.,np.float32)
                for t in bp[i['id']]+kept:ys[np.argmin(abs(i['times']-t))]=1.
                scored.append({**i,'combined':ys})
            fit_result=core.metric([i for i in scored if i['id'] in f['fit_ids']],'combined',.5,1.)
            held_result=core.metric([i for i in scored if i['id'] in f['held_ids']],'combined',.5,1.)
            return {'gate':gate,'threshold':threshold,'quantile_fit_candidates':len(pool),'fit_result':fit_result,'held_result':held_result,'prediction_receipts':receipts}
        options=[evaluate_gate(None)]+[evaluate_gate(g) for g in gates]
        ungated=options[0]['fit_result']['micro']['3'];sel=frozen['model_freeze']['mobile_selection'];original=core.metric(fit,'mobile',sel['threshold'],sel['nms_s'])['micro']['3']
        feasible=[(o['fit_result']['micro']['3']['precision'],o['fit_result']['micro']['3']['f1'],o['fit_result']['micro']['3']['recall'],-k,k) for k,o in enumerate(options[1:],1)
                  if o['fit_result']['micro']['3']['precision']>=ungated['precision']+.02 and o['fit_result']['micro']['3']['recall']>=original['recall']]
        chosen=max(feasible)[-1] if feasible else 0;selection=options[chosen]
        combined.extend(selection['held_result']['per_clip'])
        folds.append({'held_group':f['held_group'],'parent_parser':cfg,'fit_ids':f['fit_ids'],'held_ids':f['held_ids'],'fixed_mobile_fit_metric':original,
            'ungated_fit_metric':ungated,'selected_gate':selection['gate'],'selected_threshold':selection['threshold'],'selected_fit_metric':selection['fit_result']['micro']['3'],
            'held_result':selection['held_result'],'all_options':options})
        core.dump(out/'folds.json',folds)
    totals={str(t):core.NS['counts_metric'](*(sum(r['metrics'][str(t)][k] for r in combined) for k in ('tp','fp','fn'))) for t in (1,3,5)}
    short=sum(len(core.NS['short_boundaries'](i['meta'])) for i in items);missed=sum(sum(t in r['missed_s'] for t in core.NS['short_boundaries'](i['meta'])) for i in items for r in combined if r['id']==i['id'])
    outcome={'micro':totals,'folds':[ {k:v for k,v in f.items() if k!='all_options'} for f in folds],'per_clip':combined,'short_reference_count':short,'short_missed':missed,'short_omission_rate':missed/short,
            'fp_per_eligible_minute':totals['3']['fp']/(sum(int(i['mask'].sum()) for i in items)/60)}
    result=outcome['micro']['3'];incumbent=parent_result['micro']['3'];test=result['precision']>=incumbent['precision']+.02 and result['recall']>=base['micro']['3']['recall']
    outcome['predeclared_hypothesis_supported']=bool(test);outcome['delta_vs_ungated']={k:result[k]-incumbent[k] for k in ('precision','recall','f1','tp','fp','fn')}
    core.dump(out/'results.json',outcome)
    core.event(out,'persistence_gate_complete',out/'results.json',{'micro':result,'hypothesis_supported':bool(test),'promotion_allowed':False},validation_scope='case-driven6gates internally source-group heldout development16, original predictions kept; no final evaluation/encoder training')
    core.dump(out/'completion.json',{'at':core.now(),'status':'COMPLETE','phase':'persistence_motion_gate','research_complete':False,'promotion_allowed':False})
    print(result, 'hypothesis_supported',test)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);a=ap.parse_args();assert Path(a.run).name==a.run
    out=core.H/'runs'/a.run;out.mkdir(parents=True,exist_ok=False)
    try:main(out)
    except Exception:core.dump(out/'failure.json',{'at':core.now(),'status':'FAILED','traceback':traceback.format_exc()});raise
