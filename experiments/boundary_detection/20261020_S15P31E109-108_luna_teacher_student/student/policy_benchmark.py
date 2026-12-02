"""Transparent S2 controls: base10s versus threshold policy versus full1fps."""
import argparse
import ast
import hashlib
import json
from datetime import datetime
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parents[2]


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--evaluation',required=True)
    args=p.parse_args();run=HERE/'runs'/args.run;ev=run/args.evaluation
    decisions=read(ev/'candidates_and_s2.json');cfg=read(run/'config.json');data=HERE/'datasets'/cfg['dataset']
    meta=read(data/'metadata.json');byid={v['id']:v for v in meta['videos']}
    if any(byid[vid]['split']=='test' for vid in decisions):
        assert datetime.now().astimezone()>=datetime.fromisoformat('2026-10-20T17:40:00+09:00')
    out=HERE/'policy_comparisons'/(args.run+'__'+args.evaluation);out.mkdir(parents=True,exist_ok=False)
    source=ROOT/'experiments/boundary_detection/20261020_S15P31E109-105_s1_cross_benchmark/source_snapshot/20261020_cpu_cross_v1/baseline_evaluate.py'
    raw=source.read_bytes();tree=ast.parse(raw);node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='match')
    ns={'np':np};exec(compile(ast.Module(body=[node],type_ignores=[]),'<fixed-matcher>','exec'),ns)
    rows=[]
    with np.load(data/'data.npz',allow_pickle=False) as z:
        for vid,current in decisions.items():
            times=z['times__'+vid];v=byid[vid];base=[float(t) for t in times if abs(t%10.)<1e-9]
            policies={'uniform10s_base_only':dict(events=base,selected_times=base),
                      'threshold_causal_policy':current,
                      'full1fps_available_grid':dict(events=times.tolist(),selected_times=times.tolist())}
            for name,policy in policies.items():
                selected=policy['selected_times'];gt=v['boundaries'];hit=0
                for b in gt:
                    j=np.searchsorted(selected,b,side='left')
                    if 0<j<len(selected) and selected[j]-selected[j-1]<=1.+1e-9 and selected[j-1]<b<=selected[j]:hit+=1
                for tol in [1.,3.,5.]:
                    match=ns['match'](gt,policy['events'],tol);tp=match['found'];nc=len(policy['events']);nl=len(gt)
                    pr=tp/nc if nc else 0.;rc=tp/nl if nl else 0.
                    rows.append(dict(id=vid,split=v['split'],policy=name,tolerance_s=tol,found=tp,candidates=nc,labels=nl,
                                     precision=pr,recall=rc,f1=2*pr*rc/(pr+rc) if pr+rc else 0.,
                                     A_hits=hit,A_total=nl,selected_frames=len(selected),available_frames=len(times)))
    summary=[]
    for split in sorted({r['split'] for r in rows}):
        for policy in sorted({r['policy'] for r in rows}):
            for tol in [1.,3.,5.]:
                one=[r for r in rows if (r['split'],r['policy'],r['tolerance_s'])==(split,policy,tol)]
                tp=sum(r['found'] for r in one);nc=sum(r['candidates'] for r in one);nl=sum(r['labels'] for r in one)
                pr=tp/nc if nc else 0.;rc=tp/nl if nl else 0.
                summary.append(dict(split=split,policy=policy,tolerance_s=tol,videos=len(one),found=tp,candidates=nc,labels=nl,
                                    precision=pr,recall=rc,f1=2*pr*rc/(pr+rc) if pr+rc else 0.,
                                    A_hits=sum(r['A_hits'] for r in one),A_total=nl,
                                    selected_frames=sum(r['selected_frames'] for r in one),available_frames=sum(r['available_frames'] for r in one)))
    for name,value in [('per_video.json',rows),('summary.json',summary),('receipt.json',dict(run=args.run,evaluation=args.evaluation,
                  code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),matcher_sha256=hashlib.sha256(raw).hexdigest(),
                  evaluation_receipt_sha256=hashlib.sha256((ev/'receipt.json').read_bytes()).hexdigest(),
                  note='Different actual observation budgets; no equal-budget claim. Uniform/full timestamps are boundary-candidate controls, not semantic outputs. A0 for10s follows maximum1s bracketing definition. Task105 had different budget/causality/split and is not a like-for-like comparison.'))]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([r for r in summary if r['split']=='val' and r['tolerance_s']==1.]),flush=True)


if __name__=='__main__':main()
