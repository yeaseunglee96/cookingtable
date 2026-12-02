"""Compare micro/video/density-balanced selectors on saved unsupervised candidates."""
from collections import defaultdict
from datetime import datetime,timezone
import csv
import gzip
import json
from pathlib import Path
import subprocess
import numpy as np
from search import HERE,ROOT,sha,dump,table,evaluate,aggregate


def main():
    runs=['20261020_wave1_peaks_cpd','20261020_wave2_activity_slopes','20261020_wave3_spatial8','20261020_wave6_state_activity_fusion']
    out=HERE/'runs/20261020_wave11_balanced_selection';out.mkdir(parents=True,exist_ok=False)
    first=json.loads((HERE/'runs'/runs[0]/'protocol.json').read_text(encoding='utf-8'));items=first['inputs'];folds=first['fold_by_video'];ids=[i['id'] for i in items];index={v:n for n,v in enumerate(ids)}
    origins={};scores={};fields=['tp','n_pred','n_ref','f1','gt_matched_miou','symmetric_matched_iou']
    for run in runs:
        folder=HERE/'runs'/run;protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));assert protocol['fold_by_video']==folds
        other={i['id']:i for i in protocol['inputs']}
        assert all(other[i['id']]['label_sha256']==i['label_sha256'] and other[i['id']]['video_sha256']==i['video_sha256'] for i in items)
        assert json.loads((folder/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
        configs=json.loads((folder/'configurations.json').read_text(encoding='utf-8'))['configs']
        for ident,spec in configs.items():
            key=run+'/'+ident;origins[key]=dict(origin_run=run,origin_config_id=ident,configuration=spec);scores[key]=np.full((len(items),len(fields)),np.nan)
        with gzip.open(folder/'per_video_scores.csv.gz','rt',encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):scores[run+'/'+r['config_id']][index[r['video_id']]]=[float(r[k]) for k in fields]
    keys=sorted(scores);matrix=np.stack([scores[k] for k in keys]);assert np.isfinite(matrix).all()
    fold_array=np.array([folds[v] for v in ids]);density=np.array([len(i['boundaries'])/(i['duration_s']/60) for i in items]);buckets=np.digitize(density,[2,4])
    protocol=dict(created_utc=datetime.now(timezone.utc).isoformat(),execution_code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),execution_source_sha256=sha(Path(__file__)),
                  inputs=items,fold_by_video=folds,source_runs=runs,configurations=len(keys),model_calls=0,paid_calls=0,
                  policy='Human density bins (<2, 2-4, >=4 boundaries/min) are used ONLY for training-fold selection and descriptive validation slices, never as query detector input. Existing cohort and method pool are development-exposed. Standard micro F1 and interval IoU targets remain unchanged.',
                  input_hashes={run:sha(HERE/'runs'/run/'per_video_scores.csv.gz') for run in runs})
    dump(out/'protocol.json',protocol);selected=[];choices={}
    for fold in range(4):
        train=fold_array!=fold;held=fold_array==fold
        summed=matrix[:,train,:3].sum(axis=1);micro=2*summed[:,0]/np.maximum(1,summed[:,1]+summed[:,2])
        balanced=[]
        for bucket in range(3):
            mask=train&(buckets==bucket);assert mask.any();s=matrix[:,mask,:3].sum(axis=1);balanced.append(2*s[:,0]/np.maximum(1,s[:,1]+s[:,2]))
        objective_scores={'micro_f1':micro,'macro_video_f1':matrix[:,train,3].mean(axis=1),'density_macro_f1':np.mean(balanced,axis=0),'density_min_f1':np.min(balanced,axis=0),'interval_iou':matrix[:,train,4].mean(axis=1)}
        for policy,values in objective_scores.items():
            j=int(np.argmax(values));key=keys[j];selected.append(dict(policy=policy,fold=fold,selection_score=float(values[j]),**origins[key]));choices[(policy,fold)]=key
    dump(out/'selected_by_fold.json',selected);wanted={(choices[(p,folds[v])],v) for p,f in choices for v in ids};saved={}
    for run in runs:
        with gzip.open(HERE/'runs'/run/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
            for line in f:
                r=json.loads(line);key=(run+'/'+r['config_id'],r['video_id'])
                if key in wanted:saved[key]=r['times_s']
    rows=[]
    with gzip.open(out/'predictions.jsonl.gz','wt',encoding='utf-8',newline='\n') as stream:
        for policy in objective_scores:
            for i in items:
                vid=i['id'];key=choices[(policy,folds[vid])];pred=saved[(key,vid)];m=evaluate(pred,i)
                original=matrix[keys.index(key),index[vid]]
                assert np.allclose([m[k] for k in fields],original,atol=1e-10)
                rows.append(dict(policy=policy,video_id=vid,source_group=i['source_group'],fold=folds[vid],density_bucket=['under_2','2_to_4','at_least_4'][buckets[index[vid]]],**m))
                stream.write(json.dumps(dict(policy=policy,video_id=vid,**{k:origins[key][k] for k in ['origin_run','origin_config_id']},times_s=pred),separators=(',',':'))+'\n')
    table(out/'crossfit_per_video_scores.csv',rows);summary=[dict(policy=p,**aggregate([r for r in rows if r['policy']==p])) for p in objective_scores];dump(out/'crossfit_summary.json',summary)
    slices=[]
    for p,bucket in ((p,b) for p in objective_scores for b in ['under_2','2_to_4','at_least_4']):slices.append(dict(policy=p,density_bucket=bucket,**aggregate([r for r in rows if r['policy']==p and r['density_bucket']==bucket])))
    table(out/'density_slices.csv',slices)
    lines=['# 밀도 균형을 고려한 설정 선택 비교','','촘촘한 사람 분할도 정답으로 유지한다. 같은 32편의 비지도 후보 12,082설정에서 각 fold 밖의 라벨만으로 설정을 선택했다. 영상 평균/밀도별 평균/최저 밀도군 점수를 선택 기준으로 바꿔 보는 개발 분석이며, 85% 목표 지표의 정의는 바꾸지 않았다. 평가 영상의 밀도나 정답 개수를 후보 생성기에 전달하지 않았다. 새 모델 추론·API 호출은 없다.','','| 설정 선택 기준 | 검증 P | R | 경계 F1 | 구간 IoU | 대칭 IoU |','|---|---:|---:|---:|---:|---:|']
    for r in summary:lines.append(f"| {r['policy']} | {100*r['precision']:.1f}% | {100*r['recall']:.1f}% | {100*r['f1']:.1f}% | {100*r['gt_matched_miou_macro_video']:.1f}% | {100*r['symmetric_matched_iou_macro_video']:.1f}% |")
    lines+=['','각 정책은 별도 실험이다. 결과를 본 뒤 가장 높은 정책을 골라 독립 검증 성능으로 발표하지 않는다. 이전 실험을 이미 본 개발 코호트라는 한계도 유지한다. [밀도별 손익](density_slices.csv), [실제 fold별 선택](selected_by_fold.json), [영상별 점수](crossfit_per_video_scores.csv), [입력·프로토콜](protocol.json)을 보존했다.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    assert sha(Path(__file__))==protocol['execution_source_sha256'];dump(out/'validation.json',dict(status='passed',videos=len(items),candidate_configurations=len(keys),saved_prediction_records=len(rows),all_selected_predictions_recomputed=True,paid_calls=0,model_calls=0,source_unchanged=True))
    print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
