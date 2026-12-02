"""Video-specific numerical proposal thresholds, with fixed-rate controls.

No test GT count, new encoder inference, learned classifier or paid API.
"""
import gzip
import itertools
import json
import math
import subprocess
import time
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from search import HERE,ROOT,sha,dump,table,evaluate,aggregate,config_id
from adaptive_proposal_fusion import events_for,distinct_proposals


def threshold_for(scores,method,flat_policy):
    values=np.sort(np.asarray(scores,float))
    if not len(values):return None
    assert np.isfinite(values).all()
    if len(values)<2 or values[-1]-values[0]<=1e-12:
        return float(values[0]) if flat_policy=='keep' else None
    if method=='otsu':
        cuts=np.flatnonzero(np.diff(values)>0)+1;prefix=np.cumsum(values);n=len(values)
        left=prefix[cuts-1]/cuts;right=(prefix[-1]-prefix[cuts-1])/(n-cuts)
        index=int(cuts[np.argmax(cuts*(n-cuts)*(left-right)**2)])
        return float((values[index-1]+values[index])/2)
    descending=values[::-1]
    if method=='largest_gap':
        index=int(np.argmax(descending[:-1]-descending[1:]))
        return float((descending[index]+descending[index+1])/2)
    assert method=='knee'
    normalized=(descending-values[0])/(values[-1]-values[0]);gap=1-np.linspace(0,1,len(values))-normalized
    index=int(np.argmax(gap))
    if gap[index]<=1e-10 or index==0:return float(values[0]) if flat_policy=='keep' else None
    return float((descending[index-1]+descending[index])/2)


def nms_all(events,spec,duration):
    unique={};position=spec['position'];weight=spec['weighting']
    for event in events:
        t=event[position]
        if event['votes']<spec['minimum_votes'] or not 0<t<duration:continue
        if t not in unique or (event[weight],-event['spread'])>(unique[t][weight],-unique[t]['spread']):unique[t]=event
    ranked=sorted(unique.values(),key=lambda e:(-e[weight],e['spread'],e[position]));chosen=[]
    for event in ranked:
        if all(abs(event[position]-other[position])>=spec['distance_s']-1e-9 for other in chosen):chosen.append(event)
    return chosen


def pick_candidates(candidates,spec,duration):
    method=spec['method'];threshold=None
    if method.startswith('cap_'):
        limit=math.ceil(duration/60*int(method.split('_')[1]));chosen=candidates[:limit]
    else:
        threshold=threshold_for([e[spec['weighting']] for e in candidates],method,spec['flat_policy'])
        chosen=[] if threshold is None else [e for e in candidates if e[spec['weighting']]>=threshold]
    times=np.asarray(sorted(e[spec['position']] for e in chosen),float)
    return times,chosen,dict(threshold=threshold,unbounded_nms_candidates=len(candidates),chosen_count=len(chosen))


def pick(events,spec,duration):
    return pick_candidates(nms_all(events,spec,duration),spec,duration)


def main():
    started=time.perf_counter();out=HERE/'runs/20261020_wave26_adaptive_count_fusion32';out.mkdir(parents=True,exist_ok=False)
    source=HERE/'runs/20261020_wave19_late_fusion_all32';original=json.loads((source/'protocol.json').read_text(encoding='utf-8'));choices=json.loads((source/'base_choices.json').read_text(encoding='utf-8'))
    items=original['inputs'];folds=original['fold_by_video'];runs=original['config']['source_runs'];wanted={(r['source_run'],r['source_config_id']) for r in choices};predictions={};hashes={}
    for run in runs:
        path=HERE/'runs'/run/'predictions.jsonl.gz';hashes[run]=sha(path)
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=(run,r['config_id'])
                if key in wanted:predictions[(key,r['video_id'])]=r['times_s']
    configs={}
    for radius,weight,position,distance,votes,method in itertools.product([.5,1,2],['unit','inverse_global','inverse_local'],['first','median'],[1,2],[1,2],['otsu','largest_gap','knee','cap_3','cap_6']):
        policies=['keep','reject'] if not method.startswith('cap_') else [None]
        for flat in policies:
            s=dict(family='fixed_count_control' if method.startswith('cap_') else 'dynamic_count_fusion',radius_s=radius,weighting=weight,position=position,distance_s=distance,minimum_votes=votes,method=method,flat_policy=flat)
            configs[config_id(s)]=s
    protocol=dict(run_id=out.name,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  shared_source_sha256=sha(HERE/'adaptive_proposal_fusion.py'),inputs=items,fold_by_video=folds,source_run=source.name,source_choices_sha256=sha(source/'base_choices.json'),input_prediction_hashes=hashes,model_calls=0,paid_calls=0,
                  notes=['Same nine label-blind source families and four training-only leaf choices per family as W22. Exact duplicate source time lists count once. No exemplar detector or new encoder is added.',
                         'Otsu maximizes between-class score variance over distinct levels; largest-gap splits sorted scores at the largest jump; knee splits just before maximum deviation below the rank diagonal. These are fixed numerical rules, not trained heads.',
                         'Threshold is derived from this video proposal scores after greedy spacing suppression, without GT counts, timestamps, labels or density. Flat score lists are kept or rejected according to a training-selected policy. No uniform time fill.',
                         'Fixed 3/6-per-minute controls use identical candidates and greedy spacing. Dynamic methods have no rate cap. More recall can still mean many false positives.',
                         'Source leaf and fusion selection share the outer-training pool, so training ranking is optimistic. Outer validation GT never selects settings. Cohort development exposure remains.',
                         'Counterfactual count ceilings use GT only after evaluation, never in pick(). All human boundaries stay unchanged.'])
    dump(out/'protocol.json',protocol);dump(out/'configurations.json',dict(configs=configs));cv=[];selected=[];validation_rows=[];evidence=[];source_counts=[];conditions=0
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list);cache={}
            for item in items:
                vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256'];proposals=[]
                for run in runs:
                    leaves=[r for r in choices if r['fold']==fold and r['source_run']==run]
                    times=sorted({t for r in leaves for t in predictions[((run,r['source_config_id']),vid)]});proposals.append((run,times))
                proposals=distinct_proposals(proposals);source_counts.append(dict(outer_fold=fold,video_id=vid,raw_sources=len(runs),voting_sources=len(proposals),is_validation=folds[vid]==fold))
                events={r:events_for(proposals,r,item['duration_s']) for r in [.5,1,2]}
                if folds[vid]==fold:cache[vid]=events
                nms_cache={}
                for ident,s in configs.items():
                    nms_key=tuple(s[k] for k in ['radius_s','weighting','position','distance_s','minimum_votes'])
                    if nms_key not in nms_cache:nms_cache[nms_key]=nms_all(events[s['radius_s']],s,item['duration_s'])
                    pred,_,_=pick_candidates(nms_cache[nms_key],s,item['duration_s'])
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item));grouped[ident].append(row);conditions+=1
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='query_complete',fold=fold,video_id=vid,configs=len(configs))),flush=True)
            ranking_rows=[]
            for objective,metric in [('boundary_f1','f1'),('interval_iou','gt_matched_miou_macro_video')]:
                ranking=[]
                for ident,rs in grouped.items():
                    training=aggregate([r for r in rs if r['fold']!=fold]);ranking.append((training[metric],ident));ranking_rows.append(dict(objective=objective,config_id=ident,**training))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold];s=configs[ident]
                cv.extend(dict(objective=objective,**r) for r in held);selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=s,development_selection_score=value,validation=aggregate(held)))
                for item in items:
                    if folds[item['id']]!=fold:continue
                    pred,chosen,trace=pick(cache[item['id']][s['radius_s']],s,item['duration_s'])
                    evidence.append(dict(objective=objective,video_id=item['id'],config_id=ident,prediction_times_s=pred.tolist(),chosen_events=chosen,**trace))
            table(out/f'outer_fold_{fold}_selection_scores.csv',ranking_rows)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);dump(out/'selected_evidence.json',evidence);table(out/'proposal_source_counts.csv',source_counts)
    summary=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',summary)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as stream:
        import csv
        w=csv.DictWriter(stream,fieldnames=list(validation_rows[0]),lineterminator='\n');w.writeheader();w.writerows(validation_rows)
    grouped=defaultdict(list)
    for r in validation_rows:grouped[r['config_id']].append(r)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()]);dump(out/'failures.json',[])
    count_rows=[]
    for objective in ['boundary_f1','interval_iou']:
        rs=[r for r in cv if r['objective']==objective];p=sum(r['n_pred'] for r in rs);g=sum(r['n_ref'] for r in rs);upper=sum(min(r['n_pred'],r['n_ref']) for r in rs)
        count_rows.append(dict(objective=objective,n_pred=p,n_ref=g,actual_f1=aggregate(rs)['f1'],fixed_per_video_count_f1_ceiling=2*upper/(p+g),scope='Oracle diagnostic only; no count input to detector'))
    table(out/'count_allocation.csv',count_rows)
    validation=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(validation_rows),outer_query_conditions=conditions,model_calls=0,paid_calls=0,failures=0,
                    source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],shared_source_unchanged=sha(HERE/'adaptive_proposal_fusion.py')==protocol['shared_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-started)
    assert validation['source_unchanged'] and validation['shared_source_unchanged'] and validation['labels_unchanged']
    dump(out/'validation.json',validation);print(json.dumps(dict(event='complete',validation=validation,crossfit=summary,count_allocation=count_rows)),flush=True)


if __name__=='__main__':main()
