"""Nearest-subsequence topology on frozen features; no trained model or API.

Inspired by Matrix Profile VIII, DOI 10.1109/ICDM.2017.21. This is a
multivariate appearance-distance adaptation, not a reproduction of FLUSS.
"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from search import HERE,ROOT,SNAPSHOT,base,sha,dump,table,folds_for,evaluate,aggregate,config_id,select_peaks


def subsequence_distances(x,m):
    """Mean squared Euclidean distance between aligned multivariate windows."""
    x=np.asarray(x,float);length=len(x)-m+1
    assert m>=1 and length>0
    norms=np.sum(x*x,axis=1)
    frame=np.maximum(0,norms[:,None]+norms[None,:]-2*x@x.T)
    frame[frame<1e-12]=0
    result=np.zeros((length,length))
    for offset in range(m):result+=frame[offset:offset+length,offset:offset+length]
    return result/m


def nearest_nontrivial(dist,m,factor):
    n=len(dist);work=dist.copy();idx=np.arange(n);excluded=np.abs(idx[:,None]-idx[None,:])<=max(1,int(np.ceil(m*factor)))
    work[excluded]=np.inf
    nearest=np.argmin(work,axis=1);values=work[idx,nearest];nearest[~np.isfinite(values)]=-1
    return nearest,values


def corrected_arc(nearest,margin):
    """Directed arcs cross [min(i,j), max(i,j)); reciprocal arcs count twice."""
    n=len(nearest);delta=np.zeros(n+1)
    for i,j in enumerate(nearest):
        if j<0 or j==i:continue
        delta[min(i,int(j))]+=1;delta[max(i,int(j))]-=1
    arc=np.cumsum(delta)[:n];index=np.arange(n,dtype=float)
    ideal=2*index*(n-index)/max(n,1)
    cac=np.minimum(1,np.divide(arc,ideal,out=np.ones(n),where=ideal>0))
    cac[:margin]=1
    if margin:cac[-margin:]=1
    return arc,cac


def recurrence_scores(x,m,factor):
    distances=subsequence_distances(x,m);nearest,profile=nearest_nontrivial(distances,m,factor)
    arc,cac=corrected_arc(nearest,m)
    profile=np.where(np.isfinite(profile),profile,0)
    if np.max(np.abs(x-x[0]))<1e-10:
        novelty=np.zeros(len(profile));profile=np.zeros_like(profile)
    else:novelty=1-cac
    scores=dict(arc=novelty,profile=profile,hybrid=(base.rank(novelty)+base.rank(profile))/2)
    if not np.any(novelty) and not np.any(profile):scores['hybrid']=np.zeros_like(profile)
    return scores,dict(nearest=nearest.tolist(),arc_counts=arc.tolist(),corrected_arc=cac.tolist(),distance_profile=profile.tolist())


def main(run_id):
    started=time.perf_counter();cfg=json.loads((HERE/'config_recurrence.json').read_text(encoding='utf-8'));out=HERE/'runs'/run_id;out.mkdir(parents=True,exist_ok=False)
    feature_set=HERE/'feature_sets'/cfg['feature_set'];validation=json.loads((feature_set/'validation.json').read_text(encoding='utf-8'));assert validation['status']=='passed' and validation['videos']==32
    receipts=json.loads((feature_set/'receipts.json').read_text(encoding='utf-8'));items=json.loads((SNAPSHOT/'protocol.json').read_text(encoding='utf-8'))['inputs'];folds=folds_for(items,cfg['seed'],4)
    oldpred=json.loads((SNAPSHOT/'predictions.json').read_text(encoding='utf-8'))
    protocol=dict(run_id=run_id,created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  config=cfg,config_sha256=sha(HERE/'config_recurrence.json'),inputs=items,fold_by_video=folds,feature_receipts=receipts,feature_protocol_sha256=sha(feature_set/'protocol.json'),model_calls=0,paid_calls=0,
                  notes=['Original recurrence arc idea: https://www.cs.ucr.edu/~eamonn/Segmentation_ICDM.pdf (Matrix Profile VIII, ICDM 2017). No original code copied or new library installed.',
                         'Video adaptation uses mean aligned-window squared Euclidean distance on normalized frozen DINO/CLIP frame vectors. Unlike scalar z-normalized FLUSS, absolute appearance is retained. Joint vectors are concatenated and divided by sqrt(2).',
                         'Nearest neighbors exclude +/-ceil(m*factor) window starts including self. Directed crossing arcs are divided by ideal 2*i*(n-i)/n and clipped to one; m entries at each edge are neutralized.',
                         'Arc novelty is 1-CAC. Profile novelty is distance to nearest nontrivial subsequence; hybrid averages their within-video ranks. Scores are heuristics, not probabilities.',
                         'No oracle regime count is supplied: peak thresholds and rate caps are selected on outer training videos only. No uniform timestamp fill. Subsequence center time (m-1)/4 seconds is added to each peak.',
                         'Original regime extraction targets repeated patterns and can miss isolated gestures. The profile/hybrid comparison explores this limitation without changing human GT.',
                         'The entire cohort is development-exposed. Current numerical research is not an independent final evaluation; no claim to the original paper performance.'])
    dump(out/'protocol.json',protocol);configs={}
    for embedding,seconds,factor,score,distance,threshold,offset in itertools.product(cfg['embeddings'],cfg['subsequence_seconds'],cfg['neighbor_exclusion_factors'],cfg['score_types'],cfg['peak_distance_s'],cfg['thresholds'],cfg['time_offsets_s']):
        spec=dict(family='recurrence_arc_video',embedding=embedding,subsequence_s=seconds,exclusion_factor=factor,score=score,distance_s=distance,threshold=threshold,offset_s=offset);configs[config_id(spec)]=spec
    for method,budget in itertools.product(['hsv_full','hsv_tw5','lab_tw5','pelt_fixed_grid','uniform'],[3,6]):
        s=dict(family='prior_fixed_baseline',method=method,budget=budget);configs[config_id(s)]=s
    dump(out/'configurations.json',dict(configs=configs));rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream,gzip.open(out/'recurrence_graphs.jsonl.gz','wt',encoding='utf-8',newline='\n') as graph:
        for item in items:
            vid=item['id'];assert sha(ROOT/item['label'])==item['label_sha256'];r=receipts[vid];assert sha(ROOT/r['source'])==r['sha256']
            with np.load(ROOT/r['source']) as data:
                c=data['clip'].astype(float);d=data['dino_mean'].astype(float);times=data['times'].copy()
            c/=np.maximum(np.linalg.norm(c,axis=1,keepdims=True),1e-12);d/=np.maximum(np.linalg.norm(d,axis=1,keepdims=True),1e-12)
            assert np.array_equal(times,np.arange(len(times))/2)
            embeddings=dict(clip=c,dino=d,joint=np.concatenate([c,d],axis=1)/np.sqrt(2));signals={}
            for name,seconds,factor in itertools.product(cfg['embeddings'],cfg['subsequence_seconds'],cfg['neighbor_exclusion_factors']):
                m=round(seconds*2);scores,trace=recurrence_scores(embeddings[name],m,factor)
                graph.write(json.dumps(dict(video_id=vid,embedding=name,subsequence_samples=m,exclusion_factor=factor,center_offset_s=(m-1)/4,**trace),separators=(',',':'))+'\n')
                for score,values in scores.items():signals[(name,seconds,factor,score)]=values
            for ident,spec in configs.items():
                if spec['family']=='prior_fixed_baseline':pred=np.asarray(oldpred[vid][spec['method']][str(spec['budget'])],float)
                else:
                    m=round(spec['subsequence_s']*2);values=signals[(spec['embedding'],spec['subsequence_s'],spec['exclusion_factor'],spec['score'])]
                    pred=select_peaks(values,item['duration_s'],spec['distance_s'],spec['threshold'])+(m-1)/4+spec['offset_s']
                pred=np.unique(pred);pred=pred[(pred>0)&(pred<item['duration_s'])]
                rows.append(dict(config_id=ident,video_id=vid,source_group=item['source_group'],fold=folds[vid],**evaluate(pred,item)))
                stream.write(json.dumps(dict(config_id=ident,video_id=vid,times_s=pred.tolist()),separators=(',',':'))+'\n')
            print(json.dumps(dict(event='video_done',video_id=vid,configs=len(configs),conditions=len(rows))),flush=True)
    with gzip.open(out/'per_video_scores.csv.gz','wt',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    grouped=defaultdict(list)
    for row in rows:grouped[row['config_id']].append(row)
    table(out/'all_cohort_development_scores.csv',[dict(config_id=k,**configs[k],**aggregate(rs)) for k,rs in grouped.items()])
    selected=[];cv=[]
    for objective in ['boundary_f1','interval_iou']:
        for fold in range(4):
            ranking=[];training_rows=[]
            for ident,rs in grouped.items():
                training=aggregate([r for r in rs if r['fold']!=fold]);ranking.append((training['f1'] if objective=='boundary_f1' else training['gt_matched_miou_macro_video'],ident));training_rows.append(dict(config_id=ident,**training))
            table(out/f'outer_fold_{fold}_{objective}_selection_scores.csv',training_rows)
            value,ident=max(ranking);held=[r for r in grouped[ident] if r['fold']==fold]
            selected.append(dict(objective=objective,fold=fold,config_id=ident,configuration=configs[ident],development_selection_score=value,validation=aggregate(held)));cv.extend(dict(objective=objective,**r) for r in held)
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selected)
    final=[dict(objective=o,**aggregate([r for r in cv if r['objective']==o])) for o in ['boundary_f1','interval_iou']]
    dump(out/'crossfit_summary.json',final);dump(out/'failures.json',[])
    valid=dict(status='passed',videos=len(items),configurations=len(configs),conditions=len(rows),failures=0,model_calls=0,paid_calls=0,
               source_unchanged=sha(Path(__file__))==protocol['execution_source_sha256'],labels_unchanged=all(sha(ROOT/i['label'])==i['label_sha256'] for i in items),elapsed_seconds=time.perf_counter()-started)
    assert valid['source_unchanged'] and valid['labels_unchanged'];dump(out/'validation.json',valid);print(json.dumps(dict(event='complete',validation=valid,crossfit=final)),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);main(p.parse_args().run_id)
