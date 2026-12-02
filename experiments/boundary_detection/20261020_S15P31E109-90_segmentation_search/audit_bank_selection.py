"""Re-select saved W31 training scores with fixed reference-bank restrictions.

No inference or query-label tuning. All bank conditions share the same remaining
settings; unrestricted automatic selection reproduces the main run.
"""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import csv
import gzip
import json
from pathlib import Path
import subprocess
import networkx as nx
from search import HERE,ROOT,sha,dump,table,aggregate
from verify_interval_matching import verify


def numeric(row):
    text={'config_id','video_id','source_group','objective'}
    return {k:v if k in text else float(v) for k,v in row.items()}


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def main(run_name,require_neighbors=None):
    source=HERE/'runs'/run_name
    assert json.loads((source/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
    protocol=json.loads((source/'protocol.json').read_text(encoding='utf-8'))
    items={i['id']:i for i in protocol['inputs']};assert len(items)==32
    configs=json.loads((source/'configurations.json').read_text(encoding='utf-8'))['configs']
    assert len(configs)==3888
    if require_neighbors is not None:configs={i:s for i,s in configs.items() if s.get('neighbors',1)==require_neighbors}
    groups=defaultdict(set)
    for ident,s in configs.items():groups[s.get('reference_balance','all')].add(ident)
    assert set(groups)=={'all','balanced'}
    group_size=len(groups['all']);assert len(groups['balanced'])==group_size
    stripped={k:{json.dumps({a:b for a,b in configs[i].items() if a!='reference_balance'},sort_keys=True) for i in ids} for k,ids in groups.items()}
    assert stripped['all']==stripped['balanced']
    out=source/('bank_ablation' if require_neighbors is None else f'bank_ablation_fixed{require_neighbors}')
    out.mkdir(exist_ok=False)
    dump(out/'protocol.json',protocol)
    rows={(r['config_id'],r['video_id']):numeric(r) for r in read(source/'per_video_scores.csv')}
    selection=[];cv=[]
    expected={(s['objective'],s['fold']):s['config_id'] for s in json.loads((source/'selected_by_fold.json').read_text(encoding='utf-8'))}
    score_paths=[]
    for fold in range(4):
        path=source/f'outer_fold_{fold}_selection_scores.csv';score_paths.append(path)
        scores=read(path)
        for objective in ['boundary_f1','interval_iou']:
            field='f1' if objective=='boundary_f1' else 'gt_matched_miou_macro_video'
            subset=[r for r in scores if r['objective']==objective]
            for variant,k in [('all_bank','all'),('balanced_bank','balanced'),('automatic',None)]:
                allowed=set(configs) if k is None else groups[k]
                value,ident=max((float(r[field]),r['config_id']) for r in subset if r['config_id'] in allowed)
                if k is None and require_neighbors is None:assert ident==expected[objective,fold]
                policy=variant+'/'+objective
                selection.append(dict(policy=policy,variant=variant,objective=objective,fold=fold,
                    configurations_allowed=len(allowed),config_id=ident,configuration=configs[ident],development_selection_score=value))
                cv.extend(dict(policy=policy,variant=variant,objective=objective,**rows[ident,vid])
                          for vid in items if protocol['fold_by_video'][vid]==fold)
    assert len(cv)==192
    wanted={(r['config_id'],r['video_id']) for r in cv};pred={}
    with gzip.open(source/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);key=r['config_id'],r['video_id']
            if key in wanted:
                assert key not in pred;pred[key]=r['times_s']
    assert set(pred)==wanted
    for r in cv:
        item=items[r['video_id']];times=pred[r['config_id'],r['video_id']]
        graph=nx.Graph()
        for a,boundary in enumerate(item['boundaries']):
            for b,t in enumerate(times):
                if abs(boundary['time_s']-t)<=1+1e-9:graph.add_edge(('gt',a),('pred',b))
        tp=len(nx.max_weight_matching(graph,maxcardinality=True))
        assert tp==r['tp'] and len(times)-tp==r['fp'] and len(item['boundaries'])-tp==r['fn']
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as f:
        for r in cv:f.write(json.dumps(dict(policy=r['policy'],config_id=r['config_id'],video_id=r['video_id'],times_s=pred[r['config_id'],r['video_id']]),separators=(',',':'))+'\n')
    table(out/'crossfit_per_video_scores.csv',cv);dump(out/'selected_by_fold.json',selection)
    summaries=[dict(policy=policy,**aggregate([r for r in cv if r['policy']==policy])) for policy in sorted({r['policy'] for r in cv})]
    dump(out/'summary.json',summaries)
    verify(out)
    lines=['# Reference-bank size ablation','',
           'Saved outer-training score re-selection only. All-bank and balanced-bank restrictions have identical other settings. No query-label tuning, model forwards or new training. Same development-exposed32 videos,not an independent final test. These are subordinate saved-result conditions,not independent new experiments.',
           '',f'Configurations per bank: {group_size}; fixed neighbor count: {require_neighbors if require_neighbors is not None else "not restricted"}. Automatic selection reproduces the main run only when the neighbor count is not restricted.',
           '', '| Bank restriction / objective | P | R | F1 | Interval IoU | Symmetric IoU |','|---|---:|---:|---:|---:|---:|']
    for r in summaries:lines.append(f"| {r['policy']} | {r['precision']:.1%} | {r['recall']:.1%} | {r['f1']:.1%} | {r['gt_matched_miou_macro_video']:.1%} | {r['symmetric_matched_iou_macro_video']:.1%} |")
    lines+=['','Independent NetworkX maximum-cardinality boundary counts and separate scalar/NetworkX interval matching verify all192 selected rows. Bank size is the only grid factor between fixed-bank conditions,but each still selects settings on training folds. Do not convert this conditional development comparison into independent generalization evidence. Human annotations and granularity preserved.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    dump(out/'receipt.json',dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),source_run=run_name,
         code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),code_sha256=sha(Path(__file__)),
         input_hashes={p.name:sha(p) for p in score_paths+[source/'per_video_scores.csv',source/'predictions.jsonl.gz',source/'configurations.json',source/'selected_by_fold.json']},
         identical_other_settings_per_bank=group_size,require_neighbors=require_neighbors,selected_rows=192,independent_boundary_counts_checked=192,main_selection_reproduced=require_neighbors is None,model_calls=0,paid_calls=0))
    print(json.dumps(summaries))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run_name');p.add_argument('--neighbors',type=int,choices=[1,3,7]);a=p.parse_args();main(a.run_name,a.neighbors)
