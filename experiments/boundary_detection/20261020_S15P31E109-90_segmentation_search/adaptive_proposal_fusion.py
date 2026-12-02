"""Fixed numerical proposal weighting and optimal spacing; no new trained model.

Combine frozen label-blind leaves selected using each outer training pool.
Do not import reference/GT-exemplar detector predictions into this pool.
"""
import gzip
import argparse
import itertools
import json
import math
import subprocess
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from search import HERE, ROOT, sha, dump, table, evaluate, aggregate, config_id


def distinct_proposals(proposals):
    unique={}
    for name,times in proposals:
        key=tuple(sorted(set(float(t) for t in times)))
        unique.setdefault(key,[]).append(name)
    return [('+'.join(names),list(times)) for times,names in unique.items()]


def events_for(proposals, radius, duration):
    # Policies of the same source family contribute one nearest event, not votes.
    sources = [np.unique(np.asarray(times, float)) for _, times in proposals]
    anchors = sorted({float(t) for times in sources for t in times})
    events, seen = [], set()
    rates = np.asarray([max(1, len(t)) / (duration / 60) for t in sources])
    global_weights = 1 / np.sqrt(rates)
    global_weights /= global_weights.mean()
    for anchor in anchors:
        members = []
        for j, times in enumerate(sources):
            k = int(np.searchsorted(times, anchor))
            near = [float(times[n]) for n in [k-1,k] if 0 <= n < len(times)]
            if not near: continue
            t = min(near, key=lambda x: (abs(x-anchor),x))
            if abs(t-anchor) <= radius + 1e-9: members.append((j,t))
        key = tuple(members)
        if key in seen: continue
        seen.add(key)
        vals = [t for j,t in members]
        local = sum(1/math.sqrt(max(1, np.sum(np.abs(sources[j]-t)<=15))) for j,t in members)
        events.append(dict(first=min(vals), median=float(np.median(vals)), spread=max(vals)-min(vals),
                           votes=len(members), unit=float(len(members)), inverse_global=float(sum(global_weights[j] for j,t in members)),
                           inverse_local=float(local), members=[dict(source=proposals[j][0],time_s=t) for j,t in members]))
    return events


def optimal_subset(times, scores, distance, limit):
    """Maximum total score with minimum spacing and an upper bound on cuts."""
    times = np.asarray(times,float)
    scores = np.asarray(scores,float)
    order = np.argsort(times,kind='stable'); times=times[order]; scores=scores[order]
    n=len(times); limit=min(n,int(limit))
    previous=np.searchsorted(times,times-distance+1e-9,side='right')
    dp=np.zeros((n+1,limit+1));take=np.zeros((n+1,limit+1),bool)
    for i in range(1,n+1):
        skip=dp[i-1,1:]; yes=scores[i-1]+dp[previous[i-1],:limit]
        take[i,1:]=yes>skip+1e-12
        dp[i,1:]=np.maximum(skip,yes)
    chosen=[];i=n;k=limit
    while i and k:
        if take[i,k]:chosen.append(int(order[i-1]));i=int(previous[i-1]);k-=1
        else:i-=1
    return list(reversed(chosen))


def select(events, spec, duration):
    eligible=[e for e in events if e['votes']>=spec['minimum_votes'] and 0<e[spec['position']]<duration]
    # Multiple anchors can give the same representative time. Keep highest score.
    by_time={}
    for e in eligible:
        t=e[spec['position']]
        if t not in by_time or (e[spec['weighting']],-e['spread'])>(by_time[t][spec['weighting']],-by_time[t]['spread']):by_time[t]=e
    eligible=[by_time[t] for t in sorted(by_time)]
    limit=math.ceil(duration/60*spec['cap_per_min']);distance=spec['distance_s']
    if spec['selector']=='optimal':
        indices=optimal_subset([e[spec['position']] for e in eligible],[e[spec['weighting']] for e in eligible],distance,limit)
        chosen=[eligible[i] for i in indices]
    else:
        ranked=sorted(eligible,key=lambda e:(-e[spec['weighting']],e['spread'],e[spec['position']]))
        chosen=[]
        for e in ranked:
            if all(abs(e[spec['position']]-c[spec['position']])>=distance-1e-9 for c in chosen):chosen.append(e)
            if len(chosen)>=limit:break
    return np.asarray(sorted(e[spec['position']] for e in chosen),float),chosen


def main(run_id,deduplicate=False):
    start=time.perf_counter();out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    source=HERE/'runs/20261020_wave19_late_fusion_all32'
    original=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    choices=json.loads((source/'base_choices.json').read_text(encoding='utf-8'))
    items=original['inputs'];folds=original['fold_by_video'];runs=original['config']['source_runs']
    wanted={(r['source_run'],r['source_config_id']) for r in choices};predictions={};hashes={}
    for run in runs:
        path=HERE/'runs'/run/'predictions.jsonl.gz';hashes[run]=sha(path)
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=(run,r['config_id'])
                if key in wanted:predictions[(key,r['video_id'])]=r['times_s']
    configs={}
    for radius,weight,position,votes,distance,cap,selector in itertools.product([.5,1,2],['unit','inverse_global','inverse_local'],['first','median'],[1,2],[1,2],[3,6,12],['greedy','optimal']):
        s=dict(family='adaptive_proposal_fusion',radius_s=radius,weighting=weight,position=position,minimum_votes=votes,distance_s=distance,cap_per_min=cap,selector=selector)
        configs[config_id(s)]=s
    protocol=dict(run_id=out.name,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),inputs=items,fold_by_video=folds,
                  source_run=source.name,source_choices_sha256=sha(source/'base_choices.json'),input_prediction_hashes=hashes,model_calls=0,paid_calls=0,deduplicate_exact_lists=deduplicate,
                  notes=['Source leaf settings use only the corresponding outer-training pool. Training selection scores are optimistic because leaf and fusion selection share that pool. Outer validation labels never choose settings.',
                         'All four existing leaf selection policies are combined within each source run. One source run gets at most one vote per anchor. Different source runs can remain correlated.',
                         'Inverse local weighting counts source candidates within +/-15 seconds including the candidate. Inverse global weighting uses candidates per minute. These are fixed heuristics, not probabilities or learned classifiers.',
                         'Optimal selector maximizes total fixed weight under spacing and cut budget. No uniform timestamp fill, GT counts, temporal shifts, or label merging.',
                         'Current cohort is development-exposed. Candidate diagnosis informed this numerical method. Not an independent final test.'])
    dump(out/'protocol.json',protocol);dump(out/'configurations.json',dict(configs=configs))
    cv=[];selected=[];validation_rows=[];evidence=[];conditions=0;source_counts=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for fold in range(4):
            grouped=defaultdict(list);cached={}
            for item in items:
                vid=item['id'];proposals=[]
                for run in runs:
                    leaves=[r for r in choices if r['fold']==fold and r['source_run']==run]
                    times=sorted({t for r in leaves for t in predictions[((run,r['source_config_id']),vid)]})
                    proposals.append((run,times))
                raw_count=len(proposals)
                if deduplicate:proposals=distinct_proposals(proposals)
                source_counts.append(dict(outer_fold=fold,video_id=vid,raw_sources=raw_count,voting_sources=len(proposals),is_validation=folds[vid]==fold))
                events={radius:events_for(proposals,radius,item['duration_s']) for radius in [.5,1,2]}
                if folds[vid]==fold:cached[vid]=events
                for ident,s in configs.items():
                    pred,_=select(events[s['radius_s']],s,item['duration_s'])
                    row=dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item))
                    grouped[ident].append(row);conditions+=1
                    if folds[vid]==fold:
                        validation_rows.append(row);stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
                print(json.dumps(dict(event='query_complete',fold=fold,video_id=vid,configs=len(configs))),flush=True)
            ranks=[]
            for objective,metric in [('boundary_f1','f1'),('interval_iou','gt_matched_miou_macro_video')]:
                ranking=[]
                for ident,rs in grouped.items():
                    training=aggregate([r for r in rs if r['fold']!=fold]);ranking.append((training[metric],ident))
                    ranks.append(dict(objective=objective,config_id=ident,**training))
                value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
                cv.extend(dict(objective=objective,**r) for r in held)
                s=configs[ident];selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=s,development_selection_score=value,validation=aggregate(held)))
                for item in items:
                    if folds[item['id']]!=fold:continue
                    pred,chosen=select(cached[item['id']][s['radius_s']],s,item['duration_s'])
                    evidence.append(dict(objective=objective,video_id=item['id'],config_id=ident,prediction_times_s=pred.tolist(),chosen_events=chosen))
            table(out/f'outer_fold_{fold}_selection_scores.csv',ranks)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected);dump(out/'selected_evidence.json',evidence)
    table(out/'proposal_source_counts.csv',source_counts)
    summary=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',summary)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as stream:
        import csv
        w=csv.DictWriter(stream,fieldnames=list(validation_rows[0]),lineterminator='\n');w.writeheader();w.writerows(validation_rows)
    groups=defaultdict(list)
    for r in validation_rows:groups[r['config_id']].append(r)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in groups.items()])
    dump(out/'failures.json',[])
    validation=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(validation_rows),outer_query_conditions=conditions,model_calls=0,paid_calls=0,failures=0,
                    source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-start)
    assert validation['source_unchanged'] and validation['labels_unchanged']
    dump(out/'validation.json',validation)
    print(json.dumps(dict(event='complete',validation=validation,crossfit=summary)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);parser.add_argument('--deduplicate',action='store_true');args=parser.parse_args()
    main(args.run_id,args.deduplicate)
