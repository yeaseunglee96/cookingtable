"""Verify saved numerical search, report cross-fitting, and sample video cases."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import math
import sys

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image,ImageDraw,ImageFont
import cv2
from search import HERE,ROOT,sha,dump,table,match,interval_scores,aggregate


def read_csv(path):
    opener=gzip.open if str(path).endswith('.gz') else open
    with opener(path,'rt',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def numeric(row):
    text={'config_id','video_id','source_group','objective'}
    return {k:(v if k in text else float(v)) for k,v in row.items()}


def analyze(out):
    protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'));items={i['id']:i for i in protocol['inputs']}
    selected=json.loads((out/'selected_by_fold.json').read_text(encoding='utf-8'))
    final=json.loads((out/'crossfit_summary.json').read_text(encoding='utf-8'))
    specs=json.loads((out/'configurations.json').read_text(encoding='utf-8'))['configs']
    cv=[numeric(r) for r in read_csv(out/'crossfit_per_video_scores.csv')]
    cohort=read_csv(out/'all_cohort_development_scores.csv')
    lookup={(r['objective'],r['video_id']):r for r in cv}
    wanted={(r['config_id'],vid) for r in selected for vid,fold in protocol['fold_by_video'].items() if fold==r['fold']}
    predictions={};count=0;npred_total=0
    with gzip.open(out/'predictions.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            row=json.loads(line);key=(row['config_id'],row['video_id']);count+=1;npred_total+=len(row['times_s'])
            if key in wanted:predictions[key]=row['times_s']
    checks=0
    for row in cv:
        item=items[row['video_id']];pred=np.array(predictions[(row['config_id'],row['video_id'])]);truth=np.array([r['time_s'] for r in item['boundaries']])
        feasible=np.abs(truth[:,None]-pred[None,:])<=1+1e-9
        tp=int((maximum_bipartite_matching(csr_matrix(feasible),perm_type='column')>=0).sum())
        assert tp==row['tp']
        independent_iou=interval_scores(pred,item['segments'],item['duration_s'])
        assert abs(independent_iou['gt_matched_miou']-row['gt_matched_miou'])<1e-10
        checks+=1
    assert count==json.loads((out/'validation.json').read_text(encoding='utf-8'))['conditions']
    dump(out/'independent_validation.json',dict(status='passed',saved_prediction_records=count,crossfit_rows_checked=checks,
                                               matching_algorithm='sparse maximum bipartite matching independent from runner Hungarian',
                                               interval_check='recomputed from saved boundaries using same interval evaluator, not an independent IoU implementation',
                                               analysis_source_sha256=sha(Path(__file__))))
    best_f1=max(cohort,key=lambda r:float(r['f1']));best_iou=max(cohort,key=lambda r:float(r['gt_matched_miou_macro_video']))
    plt.rcParams.update({'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False})
    fig,ax=plt.subplots(figsize=(8,6))
    for family in sorted({r['family'] for r in cohort}):
        rows=[r for r in cohort if r['family']==family]
        ax.scatter([float(r['f1']) for r in rows],[float(r['gt_matched_miou_macro_video']) for r in rows],s=12,alpha=.35,label=family)
    ax.axvline(.85,ls='--',color='gray');ax.axhline(.85,ls='--',color='gray')
    ax.set(xlim=(0,1),ylim=(0,1),xlabel='Boundary F1 (+/-1 second)',ylabel='One-to-one GT interval mean IoU',title='All-cohort development sweep; not held-out scores')
    ax.legend();fig.tight_layout();fig.savefig(out/'development_tradeoff.svg');fig.savefig(out/'development_tradeoff.png',dpi=140);plt.close(fig)
    images=out/'images';images.mkdir(exist_ok=True)
    cases=[]
    # Select by declared numerical error rules, then inspect originals; no examples fabricated.
    for objective in ['boundary_f1','interval_iou']:
        rs=[r for r in cv if r['objective']==objective]
        field='f1' if objective=='boundary_f1' else 'gt_matched_miou'
        chosen=[min(rs,key=lambda r:r[field]),max(rs,key=lambda r:r[field])]
        for rank,row in enumerate(chosen):
            item=items[row['video_id']];pred=predictions[(row['config_id'],row['video_id'])];refs=item['boundaries'];truth=[r['time_s'] for r in refs]
            pairs,_=match(pred,truth,1);hitref={r for r,c in pairs};hitpred={c for r,c in pairs}
            misses=[j for j in range(len(refs)) if j not in hitref]
            if misses:
                # A middle unmatched reference, not the most visually persuasive example.
                j=misses[len(misses)//2];event='missed_reference';timestamp=truth[j];label=refs[j]['raw_label']
            elif pairs:
                j,c=pairs[len(pairs)//2];event='matched_reference';timestamp=truth[j];label=refs[j]['raw_label']
            else:
                j=0;event='reference';timestamp=truth[0];label=refs[0]['raw_label']
            name=f'{objective}_{"low" if rank==0 else "high"}_{item["id"]}.jpg'
            make_strip(ROOT/item['video'],timestamp,images/name,label)
            cases.append(dict(objective=objective,selection='lowest_video_score' if rank==0 else 'highest_video_score',video_id=item['id'],
                              config_id=row['config_id'],event=event,reference_time_s=timestamp,label=label,
                              predictions_nearby_s=[t for t in pred if abs(t-timestamp)<=10],boundary_f1=row['f1'],gt_matched_miou=row['gt_matched_miou'],
                              image='images/'+name,image_sha256=sha(images/name),status='sampled_not_human_reviewed'))
    dump(out/'visual_cases.json',cases)
    lines=['# 로컬 다방법 탐색 결과','','## 평가 상태','',
           f"실행 코드 `{protocol['execution_code_commit']}`를 먼저 공유한 뒤 **{len(items)}편**에서 {len(specs):,}설정·{count:,}조건을 실행했다. 이 평가 실행의 유료 API 호출은 0회다. 특징의 실제 모델 추론·재사용 출처는 연결된 feature_set 프로토콜과 영수증에 별도 기록한다. 4개 source-group fold 밖에서 설정을 선택하고 각 fold 안에서 평가한 예측을 합쳤다. 기존 코호트가 이미 개발에 노출되었다는 한계는 유지한다.",'',
           '| 개발 선택 목표 | Cross-fitted 경계 P | R | F1 | 일대일 구간 mIoU(영상 평균) | 대칭 IoU |','|---|---:|---:|---:|---:|---:|']
    for r in final:
        lines.append(f"| {r['objective']} | {100*r['precision']:.1f}% | {100*r['recall']:.1f}% | {100*r['f1']:.1f}% | {100*r['gt_matched_miou_macro_video']:.1f}% | {100*r['symmetric_matched_iou_macro_video']:.1f}% |")
    lines += ['', '**85%에 도달했는지는 각 수치로 판단하며 목표 미달을 숨기지 않는다.** 구간 IoU는 행동 이름을 예측한 의미 분류 점수가 아니다. 사람의 촘촘한/듬성한 분할을 그대로 정답으로 평가했다.','',
              f"전체 코호트에서 설정을 사후 선택한 개발 최고값은 경계 F1 {100*float(best_f1['f1']):.1f}% (`{best_f1['config_id']}`), 구간 mIoU {100*float(best_iou['gt_matched_miou_macro_video']):.1f}% (`{best_iou['config_id']}`)다. 두 숫자는 서로 다른 설정의 값이며 cross-fitted 결과와 구분한다.",'',
              '![개발 탐색의 경계/구간 점수](development_tradeoff.svg)','','## fold별 선택','','| 목표 | fold | 설정 | 개발 선택 점수 | 검증 F1 | 검증 mIoU |','|---|---:|---|---:|---:|---:|']
    for r in selected:
        lines.append(f"| {r['objective']} | {r['fold']} | `{r['config_id']}` | {100*r['development_selection_score']:.1f}% | {100*r['validation']['f1']:.1f}% | {100*r['validation']['gt_matched_miou_macro_video']:.1f}% |")
    baseline_note='고정 상한을 사용한 과거 기준선도 같은 평가기로 재계산했다.' if any(s['family']=='prior_fixed_baseline' for s in specs.values()) else '이 실행의 설정 목록에는 과거 고정 기준선이 없다. 동일 영상 기준선은 앞선 실행 결과와 별도로 비교한다.'
    if any(s['family']=='inherited' for s in specs.values()):baseline_note='사전 고정한 기존 분할별 정책을 같은 평가기로 재계산한 대조군을 포함한다. 원래 설정·예측의 동일성은 별도 계승 대조군 검증 기록을 따른다.'
    if any(s['family']=='frozen_joint75' for s in specs.values()):baseline_note='기존 joint75의 두 fold별 선택 정책을 같은 평가기로 재계산한 동결 대조군을 포함한다. 원래 시각·지표의 동일성은 별도 inherited_control_validation.json 기록을 따른다.'
    reference_note=protocol.get('reference_policy',protocol.get('selection',''))
    if reference_note:
        lines += ['', '**학습 라벨을 사용하는 예시 조건:** '+reference_note,'', '전체 설정 표는 사후 기술 통계다. 실제 설정 선택 입력은 fold별 `outer_fold_*_selection_scores.csv`에 보존했다.']
    lines += ['', '정확한 설정은 [selected_by_fold.json](selected_by_fold.json)과 [configurations.json](configurations.json)에 있다. '+baseline_note,'','## 실제 영상 검토용 표본','','아래 이미지는 원본 영상에서 추출한 전후 프레임이며 새 정답이나 사람 검수 완료본이 아니다. 낮은/높은 영상 점수와 중간 순번 미포착 경계라는 규칙으로 표본을 골랐다. 시각 검토 관찰은 별도 기록한다.','']
    for c in cases:
        lines += [f"### {c['objective']} / {c['selection']} / {c['video_id']}",'',
                  f"정답 {c['reference_time_s']:.2f}초: `{c['label']}`. 주변 예측: {c['predictions_nearby_s']}. 경계 F1 {100*c['boundary_f1']:.1f}%, 구간 mIoU {100*c['gt_matched_miou']:.1f}%.",'',f"![전후 원본 프레임]({c['image']})",'']
    lines += ['## 재현·검증','','- [실행 입력·설정·코드 SHA](protocol.json), [기본 검사](validation.json), [저장 예측 재검산](independent_validation.json)',
              '- [전체 개발 설정 점수](all_cohort_development_scores.csv), [cross-fitted 영상별 점수](crossfit_per_video_scores.csv), [원시 영상별 점수]('+('per_video_scores.csv.gz' if (out/'per_video_scores.csv.gz').exists() else 'per_video_scores.csv')+')',
              '- [전체 원시 예측](predictions.jsonl.gz), [실패 기록](failures.json), [시각 표본 메타데이터](visual_cases.json)',
              '', '구간 평균 IoU는 총 IoU를 정답 구간 수로 나눈 값이다. 대칭 IoU는 `max(정답 수, 예측 수)`로 나눠 남는 예측도 반영한다. 서로 다른 지표를 같은 이름으로 섞지 않는다.','']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps(dict(status='complete',crossfit=final,development_best_f1=best_f1['f1'],development_best_iou=best_iou['gt_matched_miou_macro_video'],visual_cases=len(cases))))


def make_strip(video,timestamp,path,label,heading='GT',duration=None):
    offsets=[-2,-1,-.5,0,.5,1,2]
    canvas=Image.new('RGB',(7*240,220),'white');draw=ImageDraw.Draw(canvas)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',15)
    draw.text((10,4),f'{heading} {timestamp:.2f}s | {label}',font=font,fill='black')
    cap=cv2.VideoCapture(str(video))
    targets=[]
    for col,offset in enumerate(offsets):
        target=max(0,timestamp+offset)
        if duration is not None:target=min(target,max(0,duration-.1))
        targets.append(target)
        cap.set(cv2.CAP_PROP_POS_MSEC,target*1000);ok,frame=cap.read()
        if not ok:raise RuntimeError('Frame extraction failed at '+str(target))
        im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB));im.thumbnail((236,155))
        canvas.paste(im,(col*240+(240-im.width)//2,35+(155-im.height)//2))
        draw.text((col*240+6,193),f'{target:.2f}s ({offset:+.1f})',font=font,fill='black')
    cap.release();canvas.save(path,quality=90)
    return targets


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('run_path',type=Path);analyze(ap.parse_args().run_path)
