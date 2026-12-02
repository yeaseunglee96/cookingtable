"""Frozen prediction sensitivity to evaluation tolerance, no parameter retuning."""
from collections import defaultdict
from datetime import datetime,timezone
import csv
import gzip
import json
from pathlib import Path
import subprocess
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from search import HERE,ROOT,sha,dump,table,match,metrics


def main():
    runs=['20261020_wave6_state_activity_fusion','20261020_wave10_context_exemplar_full32','20261020_wave22_adaptive_fusion_deduplicated32','20261020_wave25_recurrence_global32']
    tolerances=[.25,.5,1,1.5,2,3,5]
    out=HERE/'diagnostics/20261020_frozen_tolerance_sensitivity_v1';out.mkdir(parents=True,exist_ok=False)
    rows=[];inputs={};first=None;folds=None
    for run in runs:
        folder=HERE/'runs'/run;protocol=json.loads((folder/'protocol.json').read_text(encoding='utf-8'));items=protocol['inputs']
        assert len(items)==32 and json.loads((folder/'validation.json').read_text(encoding='utf-8'))['status']=='passed'
        assert all(sha(ROOT/i['label'])==i['label_sha256'] for i in items)
        fingerprint={i['id']:(i['label_sha256'],i['video_sha256']) for i in items}
        if first is None:first=fingerprint;folds=protocol['fold_by_video']
        else:assert fingerprint==first and protocol['fold_by_video']==folds
        with (folder/'crossfit_per_video_scores.csv').open(encoding='utf-8-sig',newline='') as stream:scores=[r for r in csv.DictReader(stream) if r['objective']=='boundary_f1']
        wanted={(r['video_id'],r['config_id']):r for r in scores};predictions={}
        with gzip.open(folder/'predictions.jsonl.gz','rt',encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);key=(r['video_id'],r['config_id'])
                if key in wanted:predictions[key]=r['times_s']
        assert len(predictions)==len(wanted)==32
        inputs[run]={name:sha(folder/name) for name in ['protocol.json','selected_by_fold.json','crossfit_per_video_scores.csv','predictions.jsonl.gz']}
        itemmap={i['id']:i for i in items}
        for key,pred in predictions.items():
            vid,config=key;item=itemmap[vid];truth=[b['time_s'] for b in item['boundaries']];density=len(truth)/(item['duration_s']/60)
            bucket='under_2_per_min' if density<2 else '2_to_4_per_min' if density<4 else 'at_least_4_per_min'
            for tolerance in tolerances:
                pairs,_=match(pred,truth,tolerance);m=metrics(len(pairs),len(pred),len(truth))
                if tolerance==1:assert m['tp']==int(float(wanted[key]['tp'])) and abs(m['f1']-float(wanted[key]['f1']))<1e-12
                errors=[pred[c]-truth[r] for r,c in pairs]
                rows.append(dict(run=run,video_id=vid,source_group=item['source_group'],config_id=config,density_bucket=bucket,tolerance_s=tolerance,
                                 duration_s=item['duration_s'],**m,signed_errors_s_json=json.dumps(errors,separators=(',',':'))))
    table(out/'per_video.csv',rows);totals=[]
    for run in runs:
        for tolerance in tolerances:
            for bucket in ['all','under_2_per_min','2_to_4_per_min','at_least_4_per_min']:
                rs=[r for r in rows if r['run']==run and r['tolerance_s']==tolerance and (bucket=='all' or r['density_bucket']==bucket)]
                m=metrics(sum(r['tp'] for r in rs),sum(r['n_pred'] for r in rs),sum(r['n_ref'] for r in rs))
                errors=np.array([v for r in rs for v in json.loads(r['signed_errors_s_json'])]);minutes=sum(r['duration_s'] for r in rs)/60
                totals.append(dict(run=run,tolerance_s=tolerance,density_bucket=bucket,videos=len(rs),**m,fp_per_minute=m['fp']/minutes,
                                   mean_signed_error_s=float(np.mean(errors)) if len(errors) else None,
                                   median_absolute_error_s=float(np.median(abs(errors))) if len(errors) else None,
                                   p90_absolute_error_s=float(np.quantile(abs(errors),.9)) if len(errors) else None,
                                   matched_over_1s_late=int(np.sum(errors>1)),matched_over_1s_early=int(np.sum(errors< -1))))
    table(out/'summary.csv',totals)
    plt.rcParams.update({'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,2,figsize=(11,8),sharex=True,sharey=True)
    buckets=['all','under_2_per_min','2_to_4_per_min','at_least_4_per_min']
    for ax,bucket in zip(axes.flat,buckets):
        for run in runs:
            rs=[r for r in totals if r['run']==run and r['density_bucket']==bucket]
            ax.plot([r['tolerance_s'] for r in rs],[r['f1'] for r in rs],marker='o',ms=3,label='W'+run.split('_')[1].replace('wave',''))
        ax.axvline(1,color='black',ls=':',lw=1);ax.axhline(.85,color='gray',ls='--',lw=1)
        ax.set(title=bucket,xlim=(0,5.1),ylim=(0,1),xlabel='Evaluation tolerance (seconds)',ylabel='One-to-one boundary F1')
    axes[0,0].legend();fig.suptitle('Saved +/-1s-selected policies; evaluation tolerance only\nPrimary target remains F1 85% at +/-1s; no configurations retuned',fontsize=11)
    fig.tight_layout();fig.savefig(out/'frozen_tolerance_curves.svg',metadata={'Date':None});fig.savefig(out/'frozen_tolerance_curves.png',dpi=140);plt.close(fig)
    lines=['# 저장 예측의 허용 오차 민감도','',
           '각 방법은 기존 ±1초 경계 F1 목표로 학습 fold에서 선택한 예측을 그대로 사용했다. 허용 오차만 바꾸었고 재학습·설정 선택·GT 이동은 없다. **주 목표는 계속 ±1초 F1 85%**다. ±3초 등의 높은 점수를 그 목표 달성으로 바꾸어 발표하지 않는다. 현재 코호트는 개발에 노출되어 독립 최종 평가가 아니다.','',
           'W10은 학습 정답 예시를 사용하는 조건이고 W6/W22/W25는 예시 정답 없이 검출한 후보에서 학습 fold로 설정을 선택한 조건이다. 같은 영상·소스 그룹 fold를 확인했지만 방법의 정보 조건은 다르다.','',
           '| 방법 | 허용 오차 | P | R | F1 | FP/분 | 매칭된 경계의 평균 signed error |',
           '|---|---:|---:|---:|---:|---:|---:|']
    for r in totals:
        if r['density_bucket']=='all' and r['tolerance_s'] in [1,3]:
            lines.append(f"| {r['run']} | ±{r['tolerance_s']}s | {r['precision']:.1%} | {r['recall']:.1%} | {r['f1']:.1%} | {r['fp_per_minute']:.2f} | {r['mean_signed_error_s']:+.3f}s |")
    lines+=['','![고정 예측의 허용 오차별 F1](frozen_tolerance_curves.svg)','',
            '양의 signed error는 정답보다 늦은 예측이다. 오차 통계는 해당 허용 오차 안에서 일대일 매칭된 쌍에 조건부인 값이며, 실패한 경계를 제외한 값이다. 전체 정확도나 모든 행동의 지연으로 일반화하지 않는다. summary.csv의 TP/FP/FN·coverage와 함께 확인해야 한다.','',
            '밀도별 표는 GT 경계 수/분으로 평가만 나누었으며 예측 후보 생성에는 그 수를 넣지 않았다. 같은 위치의 예측에도 평가 오차 범위에 따라 점수가 달라지는 현상을 보여 주는 진단이다. 유료 호출·새 모델 추론은 0회다.']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    dump(out/'receipt.json',dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),runs=runs,tolerances_s=tolerances,videos_per_run=32,per_video_rows=len(rows),summary_rows=len(totals),
         original_1s_scores_reproduced=True,configuration_selection_repeated=False,source_code_sha256=sha(Path(__file__)),code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip(),inputs=inputs,model_calls=0,paid_calls=0))
    print('\n'.join(lines[:17]),flush=True)


if __name__=='__main__':main()
