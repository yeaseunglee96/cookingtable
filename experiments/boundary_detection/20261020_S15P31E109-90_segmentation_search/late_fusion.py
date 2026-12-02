"""Nested training-only proposal fusion with exact duplicate-source suppression."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,sha,dump,table,evaluate,aggregate,config_id


def proposal_events(proposals,radius):
    unique={}
    for source,times in proposals:
        key=tuple(round(float(t),9) for t in sorted(set(times)))
        if key not in unique:unique[key]=[]
        unique[key].append(source)
    sources=[(np.asarray(k,float),v) for k,v in unique.items()];anchors=sorted({t for times,aliases in sources for t in times});seen=set();events=[]
    for anchor in anchors:
        members=[]
        for j,(times,aliases) in enumerate(sources):
            idx=int(np.searchsorted(times,anchor));near=[float(times[p]) for p in [idx-1,idx] if 0<=p<len(times)]
            if not near:continue
            t=min(near,key=lambda t:(abs(t-anchor),t))
            if abs(t-anchor)<=radius+1e-9:members.append((j,t))
        key=tuple(members)
        if key in seen:continue
        seen.add(key);values=[t for j,t in members]
        events.append(dict(votes=len(members),first=min(values),median=float(np.median(values)),last=max(values),spread=max(values)-min(values),
                           members=[dict(time_s=t,source_aliases=sources[j][1]) for j,t in members]))
    return events,len(sources)


def pick(events,position,min_votes,distance,cap,duration):
    ordered=sorted((e for e in events if e['votes']>=min_votes),key=lambda e:(-e['votes'],round(e['spread'],9),e[position]));chosen=[]
    limit=math.ceil(duration/60*cap) if cap else math.inf
    for e in ordered:
        t=e[position]
        if 0<t<duration and all(abs(t-c[position])>=distance-1e-9 for c in chosen):chosen.append(e)
        if len(chosen)>=limit:break
    return np.array(sorted({e[position] for e in chosen}),float),chosen


def main(run_id,config_name='config_late_fusion.json'):
    cfg=json.loads((HERE/config_name).read_text(encoding='utf-8'));start=time.perf_counter();runs=cfg['source_runs'];out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    first=json.loads((HERE/'runs'/runs[0]/'protocol.json').read_text(encoding='utf-8'));items=first['inputs'];folds=first['fold_by_video'];ids=[i['id'] for i in items];index={v:n for n,v in enumerate(ids)}
    assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in items)
    density=np.array([len(i['boundaries'])/(i['duration_s']/60) for i in items]);bins=np.digitize(density,[2,4]);fold_array=np.array([folds[v] for v in ids]);base_choices={};choice_rows=[];wanted=set();input_hashes={}
    for run in runs:
        folder=HERE/'runs'/run;protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));assert protocol['fold_by_video']==folds
        assert json.loads((folder/'validation.json').read_text(encoding='utf-8'))['status']=='passed';other={i['id']:i for i in protocol['inputs']}
        assert all(other[i['id']]['label_sha256']==i['label_sha256'] and other[i['id']]['video_sha256']==i['video_sha256'] for i in items)
        specs=json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs'];keys=sorted(specs);mapping={k:j for j,k in enumerate(keys)};matrix=np.full((len(keys),len(items),4),np.nan)
        path=folder/'per_video_scores.csv.gz';input_hashes[run]=sha(path)
        with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):matrix[mapping[r['config_id']],index[r['video_id']]]=[float(r[k]) for k in ['tp','n_pred','n_ref','gt_matched_miou']]
        assert np.isfinite(matrix).all()
        for fold,objective,policy in itertools.product(range(4),['boundary_f1','interval_iou'],cfg['base_selection']):
            train=fold_array!=fold
            if policy=='density_macro_f1':
                values=[]
                for bucket in range(3):
                    mask=train&(bins==bucket);assert mask.any();s=matrix[:,mask,:3].sum(axis=1);values.append(2*s[:,0]/np.maximum(1,s[:,1]+s[:,2]))
                value=np.mean(values,axis=0)
            elif objective=='boundary_f1':
                s=matrix[:,train,:3].sum(axis=1);value=2*s[:,0]/np.maximum(1,s[:,1]+s[:,2])
            else:value=matrix[:,train,3].mean(axis=1)
            j=int(np.argmax(value));key=(run,keys[j]);base_choices[(fold,objective,policy,run)]=key;wanted.add(key)
            choice_rows.append(dict(fold=fold,objective=objective,base_selection=policy,source_run=run,source_config_id=keys[j],configuration=specs[keys[j]],training_score=float(value[j])))
    predictions={}
    for run in runs:
        with gzip.open(HERE/'runs'/run/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
            for line in f:
                r=json.loads(line);key=(run,r['config_id'])
                if key in wanted:predictions[(key,r['video_id'])]=r['times_s']
    assert len(predictions)==len(wanted)*len(items)
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  config=cfg,config_sha256=sha(HERE/config_name),config_file=config_name,inputs=items,fold_by_video=folds,input_score_hashes=input_hashes,model_calls=0,paid_calls=0,notes=[cfg['note'],
                  'Both leaf and fusion settings use the same outer-training pool. Training selection scores may be optimistic; outer validation labels never enter either choice.',
                  'Median times interpolate proposal timestamps; no new subframe visual evidence. Exact duplicated time lists are one vote. Nonidentical sources can still be correlated.'])
    dump(out/'protocol.json',protocol);dump(out/'base_choices.json',choice_rows);configs={}
    for objective,policy,radius,position,votes,distance,cap in itertools.product(['boundary_f1','interval_iou'],cfg['base_selection'],cfg['radii_s'],cfg['positions'],cfg['minimum_votes'],cfg['minimum_distance_s'],cfg['cap_per_min']):
        s=dict(family='late_proposal_fusion',base_objective=objective,base_selection=policy,radius_s=radius,position=position,minimum_votes=votes,distance_s=distance,cap_per_min=cap);configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));selected=[];cv=[];validation_rows=[];evidence=[];conditions=0
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list)
            for item in items:
                vid=item['id'];cache={}
                for objective,policy,radius in itertools.product(['boundary_f1','interval_iou'],cfg['base_selection'],cfg['radii_s']):
                    proposals=[(run+'/'+base_choices[(fold,objective,policy,run)][1],predictions[(base_choices[(fold,objective,policy,run)],vid)]) for run in runs]
                    cache[(objective,policy,radius)]=proposal_events(proposals,radius)
                for ident,s in configs.items():
                    events,distinct=cache[(s['base_objective'],s['base_selection'],s['radius_s'])];pred,_=pick(events,s['position'],s['minimum_votes'],s['distance_s'],s['cap_per_min'],item['duration_s'])
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item));grouped[ident].append(row);conditions+=1
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='late_fusion_query',fold=fold,video_id=vid,configs=len(configs))),flush=True)
            selection_rows=[]
            for objective in ['boundary_f1','interval_iou']:
                ranking=[]
                for ident,rs in grouped.items():
                    if configs[ident]['base_objective']!=objective:continue
                    train_rows=[r for r in rs if r['fold']!=fold];train=aggregate(train_rows);selection_metric='f1' if objective=='boundary_f1' else 'gt_matched_miou_macro_video'
                    if objective=='boundary_f1' and cfg.get('fusion_boundary_selection')=='density_macro_f1':
                        parts=[[r for r in train_rows if bins[index[r['video_id']]]==bucket] for bucket in range(3)];assert all(parts)
                        value=float(np.mean([aggregate(part)['f1'] for part in parts]));selection_metric='density_macro_f1'
                    else:value=train[selection_metric]
                    ranking.append((value,ident));selection_rows.append(dict(objective=objective,config_id=ident,selection_metric=selection_metric,selection_value=value,**train))
                value,ident=max(ranking);s=configs[ident];held=[r for r in grouped[ident] if r['fold']==fold];selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=s,selection_metric='density_macro_f1' if objective=='boundary_f1' and cfg.get('fusion_boundary_selection')=='density_macro_f1' else objective,development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
                for item in items:
                    vid=item['id']
                    if folds[vid]!=fold:continue
                    proposals=[(run+'/'+base_choices[(fold,objective,s['base_selection'],run)][1],predictions[(base_choices[(fold,objective,s['base_selection'],run)],vid)]) for run in runs];events,distinct=proposal_events(proposals,s['radius_s']);pred,chosen=pick(events,s['position'],s['minimum_votes'],s['distance_s'],s['cap_per_min'],item['duration_s'])
                    evidence.append(dict(objective=objective,video_id=vid,config_id=ident,source_runs=len(runs),distinct_time_lists=distinct,prediction_times_s=pred.tolist(),chosen_events=chosen))
            table(out/f'outer_fold_{fold}_selection_scores.csv',selection_rows)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);dump(out/'selected_evidence.json',evidence);final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']];dump(out/'crossfit_summary.json',final)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(validation_rows[0]),lineterminator='\n');w.writeheader();w.writerows(validation_rows)
    grouped=defaultdict(list)
    for row in validation_rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()]);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(validation_rows),outer_query_conditions=conditions,model_calls=0,paid_calls=0,failures=0,source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert valid['source_unchanged'] and valid['labels_unchanged'];dump(out/'validation.json',valid);print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);p.add_argument('--config',default='config_late_fusion.json');p.add_argument('--wait-for-runs',action='store_true');a=p.parse_args()
    cfg=json.loads((HERE/a.config).read_text(encoding='utf-8'));last=0
    while a.wait_for_runs:
        pending=[r for r in cfg['source_runs'] if not (HERE/'runs'/r/'validation.json').exists()]
        if not pending:break
        if time.monotonic()-last>60:print(json.dumps(dict(event='waiting_for_source_runs',pending=pending)),flush=True);last=time.monotonic()
        time.sleep(5)
    main(a.run_id,a.config)
