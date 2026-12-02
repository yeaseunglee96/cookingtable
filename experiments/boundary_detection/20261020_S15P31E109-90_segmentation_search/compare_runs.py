"""Paired descriptive comparisons of saved predictions, preserving all human splits."""
import argparse
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
import numpy as np
from search import sha,dump,table,match,metrics


def read_run(path,variant=None):
    protocol=json.loads((path/'protocol.json').read_text(encoding='utf-8'));items={i['id']:i for i in protocol['inputs']}
    with (path/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as f:raw=list(csv.DictReader(f))
    if raw and 'variant' in raw[0]:
        assert variant is not None,'A saved-condition table requires an explicit variant'
        raw=[r for r in raw if r['variant']==variant]
        assert len(raw)==2*len(items) and len({(r['objective'],r['video_id']) for r in raw})==len(raw)
    else:assert variant is None
    rows=[{k:(v if k in ['objective','config_id','video_id','source_group'] else float(v)) for k,v in r.items() if k not in ['variant','policy']} for r in raw]
    wanted={(r['config_id'],r['video_id']) for r in rows};predictions={}
    with gzip.open(path/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);key=(r['config_id'],r['video_id'])
            if key in wanted:predictions[key]=r['times_s']
    return protocol,items,rows,predictions


def main(before,after,before_variant=None,after_variant=None,output_name='comparison_with_previous'):
    pa,ia,ra,pra=read_run(before,before_variant);pb,ib,rb,prb=read_run(after,after_variant)
    assert set(ia)==set(ib),'Matched video cohort is mandatory'
    for vid in ia:
        assert ia[vid]['label_sha256']==ib[vid]['label_sha256'] and ia[vid]['video_sha256']==ib[vid]['video_sha256']
        assert pa['fold_by_video'][vid]==pb['fold_by_video'][vid]
    assert output_name and output_name.replace('_','').replace('-','').isalnum()
    out=after/output_name;out.mkdir(exist_ok=False)
    norm=lambda s:' '.join(s.lower().split())
    counts=Counter(norm(s['label']) for i in ia.values() for s in i['segments'])
    slices=[];per_video=[]
    for name,items,rows,preds in [('before',ia,ra,pra),('after',ib,rb,prb)]:
        for objective in ['boundary_f1','interval_iou']:
            selected=[r for r in rows if r['objective']==objective]
            buckets=defaultdict(list);label_hits=defaultdict(lambda:[0,0])
            for r in selected:
                i=items[r['video_id']];density=len(i['boundaries'])/(i['duration_s']/60)
                bucket='under_2_per_min' if density<2 else '2_to_4_per_min' if density<4 else 'at_least_4_per_min';buckets[bucket].append(r)
                pred=preds[(r['config_id'],r['video_id'])];pairs,_=match(pred,[b['time_s'] for b in i['boundaries']],1);hit={r for r,c in pairs}
                for j,b in enumerate(i['boundaries']):
                    n=counts[norm(b['raw_label'])];frequency='singleton' if n==1 else '2_to_4' if n<5 else 'at_least_5'
                    label_hits[frequency][0]+=j in hit;label_hits[frequency][1]+=1
                per_video.append(dict(run=name,objective=objective,video_id=i['id'],source_group=i['source_group'],boundaries_per_min=density,**{k:r[k] for k in ['tp','fp','fn','n_ref','n_pred','precision','recall','f1','gt_matched_miou','symmetric_matched_iou']}))
            for bucket,rs in buckets.items():
                m=metrics(sum(r['tp'] for r in rs),sum(r['n_pred'] for r in rs),sum(r['n_ref'] for r in rs))
                slices.append(dict(run=name,objective=objective,slice_type='human_boundary_density',bucket=bucket,videos=len(rs),**m,gt_matched_miou_macro_video=np.mean([r['gt_matched_miou'] for r in rs])))
            for bucket,(hits,total) in label_hits.items():
                slices.append(dict(run=name,objective=objective,slice_type='exact_label_string_frequency',bucket=bucket,tp=hits,n_ref=total,recall=hits/total))
    table(out/'per_video.csv',per_video);table(out/'slices.csv',slices)
    groups=sorted({i['source_group'] for i in ia.values()});rng=np.random.default_rng(90);sample=rng.integers(0,len(groups),size=(10000,len(groups)));uncertainty=[]
    for objective,field in [('boundary_f1','f1'),('interval_iou','gt_matched_miou')]:
        estimates=[];points=[]
        for rows in [ra,rb]:
            selected=[r for r in rows if r['objective']==objective]
            stats=np.array([[sum(r[k] for r in selected if r['source_group']==g) for k in ['tp','n_pred','n_ref','gt_matched_miou']]+[sum(r['source_group']==g for r in selected)] for g in groups])
            boot=stats[sample].sum(axis=1);full=stats.sum(axis=0)
            if field=='f1':est=2*boot[:,0]/np.maximum(1,boot[:,1]+boot[:,2]);point=2*full[0]/(full[1]+full[2])
            else:est=boot[:,3]/boot[:,4];point=full[3]/full[4]
            estimates.append(est);points.append(point)
        delta=estimates[1]-estimates[0]
        uncertainty.append(dict(objective=objective,metric=field,before=points[0],after=points[1],delta=points[1]-points[0],paired_group_bootstrap_95_percentile_delta=np.quantile(delta,[.025,.975]).tolist()))
    receipt=dict(before=str(before),after=str(after),before_variant=before_variant,after_variant=after_variant,videos=len(ia),source_groups=len(groups),bootstrap_replicates=10000,seed=90,results=uncertainty,
                 warning='Descriptive conditional bootstrap keeps saved selected configurations fixed, does not repeat selection, and does not undo development exposure. Not an independent generalization confidence claim.',
                 frequency_definition='Exact normalized strings, not merged semantic classes. Frequency slices report boundary recall only: unmatched predictions have no semantic class, so class precision/F1 cannot be inferred.',
                 execution_source_sha256=sha(Path(__file__)),inputs={str(p/'crossfit_per_video_scores.csv'):sha(p/'crossfit_per_video_scores.csv') for p in [before,after]})
    dump(out/'paired_uncertainty.json',receipt)
    lines=['# 같은 영상에서의 이전 결과 비교','',receipt['warning'],'','| 목표 | 이전 | 이후 | 차이 | 조건부 그룹 bootstrap 차이 95% 범위 |','|---|---:|---:|---:|---:|']
    for r in uncertainty:
        lo,hi=r['paired_group_bootstrap_95_percentile_delta'];lines.append(f"| {r['objective']} | {100*r['before']:.1f}% | {100*r['after']:.1f}% | {100*r['delta']:+.1f}%p | {100*lo:+.1f}~{100*hi:+.1f}%p |")
    lines+=['','사람의 분할을 합치거나 옮기지 않았다. [밀도·빈도별 결과](slices.csv), [영상별 결과](per_video.csv), [계산 영수증](paired_uncertainty.json)을 함께 본다. 빈도는 의미 클래스를 통합한 빈도가 아니라 원문을 소문자·공백 정규화한 문자열 빈도다. 의미 예측이 없는 경계 검출에서 라벨별 precision/F1을 임의로 만들지 않는다.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8');print(json.dumps(receipt,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('before',type=Path);p.add_argument('after',type=Path);p.add_argument('--before-variant');p.add_argument('--after-variant');p.add_argument('--output-name',default='comparison_with_previous');a=p.parse_args();main(a.before,a.after,a.before_variant,a.after_variant,a.output_name)
