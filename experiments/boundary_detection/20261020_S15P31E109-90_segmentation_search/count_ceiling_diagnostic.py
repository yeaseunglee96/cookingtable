"""Necessary count-allocation limits for frozen predictions; oracle diagnostic."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import subprocess
from search import HERE,sha,dump,table


def main():
    source=HERE/'diagnostics/20261020_frozen_tolerance_sensitivity_v1/per_video.csv'
    with source.open(encoding='utf-8-sig',newline='') as stream:rows=[r for r in csv.DictReader(stream) if float(r['tolerance_s'])==1]
    out=HERE/'diagnostics/20261020_frozen_count_ceiling_v1';out.mkdir(parents=True,exist_ok=False)
    totals=[]
    for run in sorted({r['run'] for r in rows}):
        for bucket in ['all','under_2_per_min','2_to_4_per_min','at_least_4_per_min']:
            rs=[r for r in rows if r['run']==run and (bucket=='all' or r['density_bucket']==bucket)]
            p=sum(int(r['n_pred']) for r in rs);g=sum(int(r['n_ref']) for r in rs);t=sum(int(r['tp']) for r in rs)
            upper=sum(min(int(r['n_pred']),int(r['n_ref'])) for r in rs)
            excess=sum(max(0,int(r['n_pred'])-int(r['n_ref'])) for r in rs)
            shortage=sum(max(0,int(r['n_ref'])-int(r['n_pred'])) for r in rs)
            assert t<=upper and p-upper==excess and g-upper==shortage
            minimum_edits=None
            for edits in range(excess+shortage+1):
                best=max(2*(upper+add)/(p+g+add-(edits-add)) for add in range(max(0,edits-excess),min(shortage,edits)+1))
                if best>=.85-1e-12:minimum_edits=edits;break
            totals.append(dict(run=run,density_bucket=bucket,videos=len(rs),n_pred=p,n_ref=g,tp=t,actual_f1=2*t/(p+g),
                               fixed_per_video_count_oracle_tp=upper,fixed_per_video_count_f1_ceiling=2*upper/(p+g),
                               excess_predictions_by_video=excess,missing_predictions_by_video=shortage,
                               oracle_minimum_count_additions_or_deletions_for_85=minimum_edits))
    table(out/'summary.csv',totals)
    lines=['# 고정 예측의 영상별 경계 개수 상한','',
           '**GT를 바꾸지 않는 사후 진단**이다. 영상 i에서 일대일 TP는 아무리 시간을 잘 옮겨도 min(예측 수, GT 수) 이하다. 따라서 현재 영상별 예측 수를 유지한 micro F1 상한은 2Σmin(Pi,Gi)/(ΣPi+ΣGi)다. 실제 검출 성능이나 달성 가능한 알고리즘 점수가 아니다. 영상 간 개수를 합친 단순 상한과 달리 다른 영상의 예측으로 이 영상의 GT를 맞출 수 없다는 제약을 포함한다.','',
           '| 방법 | 밀도 | 현재 F1 | 영상별 개수 고정 F1 상한 | 영상별 과잉 / 부족 | 85%가 가능해지기 위한 최소 개수 편집(oracle) |',
           '|---|---|---:|---:|---:|---:|']
    for r in totals:
        lines.append(f"| {r['run']} | {r['density_bucket']} | {r['actual_f1']:.1%} | {r['fixed_per_video_count_f1_ceiling']:.1%} | {r['excess_predictions_by_video']} / {r['missing_predictions_by_video']} | {r['oracle_minimum_count_additions_or_deletions_for_85']} |")
    lines+=['','과잉은 각 영상에서 max(Pi−Gi,0), 부족은 max(Gi−Pi,0)를 더한 값이다. 두 값은 현재 실제 FP/FN과 다르다. 위치를 이미 완벽하게 맞춘다는 비현실적인 조건에서 계산한 개수 불균형이다.','',
            '최소 개수 편집은 부족한 영상에 후보 하나를 추가하거나 과잉인 영상에서 하나를 제거하는 oracle 편집의 하한이다. 현재 TP가 이미 위 상한과 같다고 가정하고, 가능한 추가/제거 수를 전부 비교했다. 실제 알고리즘의 오차는 더 클 수 있다. 이 계산에 사용하는 GT 개수는 진단 전용이며 테스트 영상의 검출기에 입력할 수 없다.','',
            '상한이 85%보다 낮으면 현재 예측의 시간 위치만 보정해서는 85%에 도달할 수 없다. 상한이 높아도 실제 달성을 보장하지 않는다. 사람의 촘촘함/듬성함을 오류로 분류하거나 GT를 병합하지 않는다. 기본 목표는 계속 ±1초 F1 85%다. 유료 호출·새 모델 추론은 0회다.']
    (out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    dump(out/'receipt.json',dict(status='passed',input_sha256=sha(source),source_code_sha256=sha(Path(__file__)),code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip(),rows=len(totals),scope='Oracle count-allocation diagnostic only; not detector performance',model_calls=0,paid_calls=0))
    print('\n'.join(lines[:10]))


if __name__=='__main__':main()
