"""Build the reviewable local handoff from preserved receipts, without new runs."""
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import numpy as np

H=Path(__file__).resolve().parent; R=H.parents[2]
def read(p): return json.loads(p.read_text('utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
D=H/'runs/diagnostic_v3'; C=H/'runs/calibration_v2'; T=H/'runs/trained_v1'
base=read(D/'baseline_replay.json'); cv=read(C/'group_cv.json'); trained=read(T/'trained_comparison.json'); inputs=read(D/'input_checks.json')
by_id={i['id']:i for i in inputs}
with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f: manifest={r['video_id']:r for r in csv.DictReader(f)}
refs={r['id']:r['references_s'] for r in base['baseline']['per_clip']}
folds=[]
for p in sorted(T.glob('sigma*/fold*/receipt.json')):
    a=read(p); ids=a['fit_ids']; held=a['held_ids']; positive_mass=0.; positive_samples=eligible_samples=0
    for id in ids:
        with np.load(H.with_name('20261026_S15P31E109-193_human_dev')/'runs/frozen_v3/features'/(id+'.npz')) as z:
            t=z['timestamps_s']; mask=z['evaluation_mask']; y=np.zeros(len(t))
            for boundary in refs[id]: y=np.maximum(y,np.exp(-.5*((t-boundary)/a['sigma'])**2))
            eligible_samples+=int(mask.sum()); positive_mass+=float(y[mask].sum()); positive_samples+=int((y[mask]>=.5).sum())
    folds.append({'fold':str(p.parent.relative_to(T)).replace('\\','/'),'fit_videos':len(ids),'held_videos':len(held),
        'fit_duration_s':sum(float(manifest[id]['duration_s']) for id in ids),'held_duration_s':sum(float(manifest[id]['duration_s']) for id in held),
        'fit_boundaries':sum(len(refs[id]) for id in ids),'held_boundaries':sum(len(refs[id]) for id in held),
        'fit_eligible_samples':eligible_samples,'fit_soft_positive_mass':positive_mass,'fit_samples_target_ge_05':positive_samples,
        'fit_positive_fraction_target_ge_05':positive_samples/eligible_samples,'positive_weight':a['positive_weight'],
        'selected':a['selected'],'fit_metric':a['fit_micro']['3'],'held_metric':a['held_result']['micro']['3'],
        'held_prediction_count':sum(len(r['predictions_s']) for r in a['held_result']['per_clip']),
        'train_s':a['train_s'],'peak_allocated_bytes':a['peak_allocated_bytes'],
        'fit_ids':ids,'held_ids':held,'held_group':by_id[held[0]]['group']})
dump(H/'fold_summary.json',folds)
identities=[]
for p in sorted(H.glob('runs/**/*')):
    if p.is_file() and p.name in ('checkpoint.pt','scores.npz','protocol.json','training_protocol.json','selection_protocol.json','environment.json','process_receipt.json','completion.json','receipt.json'):
        identities.append({'path':str(p.relative_to(H)).replace('\\','/'),'bytes':p.stat().st_size,'sha256':sha(p)})
dump(H/'artifact_manifest.json',identities)
totaltime=sum(f['train_s'] for f in folds); maxmem=max(f['peak_allocated_bytes'] for f in folds)
summary={'at':datetime.now(timezone.utc).isoformat(),'jira':'S15P31E109-193','question_folder':str(H.relative_to(R)).replace('\\','/'),
    'round_status':'COMPLETE','research_state':'awaiting_next_hypothesis_decision','promotion_allowed':False,'final_evaluation_opened':False,
    'result':'No improvement confirmed; retain frozen MobileNet comparator; do not promote trained/calibrated candidates',
    'counts':{'videos':16,'explicitly_reviewed_segments':302,'boundaries':286,'short_boundaries':126,'media_full_sha_verified':8,'media_lfs_pointer_only':8},
    'baseline':{k:v['micro']['3'] for k,v in base.items()},'calibration_cv':cv['micro']['3'],'trained_cv':{k:v['micro']['3'] for k,v in trained.items()},
    'train_s_total_excludes_load_selection_io':totaltime,'peak_allocated_bytes':maxmem,
    'validation':'verification.json independent Hungarian cardinality and 12 fold group/hash checks PASS',
    'progress_reconciliation':{'path':'runs/trained_v1/progress.json','observed_status':'RUNNING','meaning':'last fold heartbeat; not an active process','terminal_evidence':['runs/trained_v1/completion.json','runs/trained_v1/process_receipt.json'],'historical_progress_preserved':True},
    'remaining':['No independent final test','No model promotion','No full video decode/end-to-end latency measurement','No complete-run or checkpoint resume validation','One seed only','Unknown-source grouping does not prove source independence','No Git commit/push/MR'],
    'usage':{'direct_api_calls':0,'agy_calls':0,'runpod_calls':0,'external_model_tokens':0,'billing_amount':None,'billing_reason':'no external model/infrastructure call; local electricity not measured'}}
dump(H/'summary.json',summary)

(H/'figures').mkdir(exist_ok=True)
(H/'figures/flow.svg').write_text('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 190"><title>사람 검수 개발 자료의 제한된 개선 비교</title><desc>검수와 특징을 검증하고 고정 모델을 재현한 뒤 그룹 분리 보정과 학습을 비교한다. 개선 미확인으로 승격하지 않는다.</desc><defs><marker id="reviewed-flow-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#8050b9"/></marker></defs><g font-family="Pretendard,sans-serif" fill="#302638" font-size="17">'''+''.join(f'''<g data-step="{n+1}" data-label="{title}"><rect x="{20+n*255}" y="30" width="235" height="125" rx="8" fill="white" stroke="#8050b9"/><text x="{137+n*255}" y="69" text-anchor="middle">{title}</text><text x="{137+n*255}" y="104" text-anchor="middle" font-size="15">{line}</text><text x="{137+n*255}" y="131" text-anchor="middle" font-size="14">{detail}</text>'''+(f'''<path class="flow-line" d="M{255+n*255} 92H{273+n*255}" fill="none" stroke="#8050b9" marker-end="url(#reviewed-flow-arrow)"/>''' if n<3 else '')+'</g>' for n,(title,line,detail) in enumerate([('검수·해시 검증','16편 · 302 reviewed 구간','원본 8편 / 포인터 8편 구분'),('고정 모델 재현','TCN 경계 16/16 일치','CUDA score 최대차 3.58e-7'),('출처 그룹 제외 비교','보정 16조건 · 학습 2조건','불명 출처 11편은 한 그룹'),('개선 미확인','F1 50.26 → 49.62 / 28.09','추가 확대·운영 승격 없음')]))+'</g></svg>',encoding='utf-8')

def metricrow(name,x,note):
    v=x['micro']['3']; short=x.get('short_omission_rate')
    if short is None: short=x['short_missed']/x['short_reference_count']
    return f"| {name} | {v['precision']*100:.2f} | {v['recall']*100:.2f} | {v['f1']*100:.2f} | {v['tp']}/{v['fp']}/{v['fn']} | {x['fp_per_eligible_minute']:.3f} | {short*100:.2f} | {note} |"
rows='\n'.join([metricrow('고정 차분 TCN',base['baseline'],'1회 · 고정 재현'),metricrow('고정 MobileNet 확인기',base['mobile'],'1회 · 고정 재현'),metricrow('threshold/NMS 보정 LOGO',cv,'6개 그룹 · 16조건'),*[metricrow('학습 TCN σ'+k,v,'6개 그룹 · seed193 1개') for k,v in trained.items()]])
foldtable='\n'.join(f"| {f['fold']} | {f['fit_videos']}/{f['held_videos']} | {f['fit_duration_s']:.1f}/{f['held_duration_s']:.1f} | {f['fit_boundaries']}/{f['held_boundaries']} | {f['fit_positive_fraction_target_ge_05']*100:.1f}% | {f['selected']['threshold']}/{f['selected']['nms_s']} | {f['fit_metric']['f1']*100:.1f}/{f['held_metric']['f1']*100:.1f} | {f['held_prediction_count']} |" for f in folds)
missing='\n'.join(f"| {i['oid']} | {manifest[i['id']]['path']} | {i['review_path']} |" for i in inputs if i['media_sha256'] is None)
toltable='\n'.join(f"| {name} | ±{tol}초 | {v['precision']*100:.2f}/{v['recall']*100:.2f}/{v['f1']*100:.2f} | 1회 · 개발16/286경계 |" for name,x in [('고정 TCN',base['baseline']),('고정 MobileNet',base['mobile']),('보정 LOGO',cv),*[(f'학습 σ{k}',v) for k,v in trained.items()]] for tol,v in x['micro'].items())
macro='\n'.join(f"| 학습 σ{k} | {np.mean([f['result']['micro']['3']['f1'] for f in v['folds']])*100:.2f} | {min(f['result']['micro']['3']['f1'] for f in v['folds'])*100:.2f}–{max(f['result']['micro']['3']['f1'] for f in v['folds'])*100:.2f} | 6개 그룹 · 동일 seed 1개 |" for k,v in trained.items())
report=f'''# 검수 구간으로 보정하거나 학습하면 고정 경계 모델보다 나아지는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 작업 지원 Codex · 2026-10-26 · 제한 회차 완료, 개선 미확인 · 후속 제안 대기 |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S15P31E109-1 |
| 질문 | 고정 모델의 사람 개발 자료 FP/FN을 줄일 수 있는가 |
| 대상 | 개인 검수 개발16편 · reviewed:true 302구간 · 286경계 · 짧은 경계126개 |
| 정답 성격 | B 개인 사람 검수 · human_reviewed_personal · 저자별 참조 유지, 팀 합의 아님 |
| 평가 층 | 시간 경계 후보 위치 · 의미 판독 정확도 미측정 |
| 판독 주체 | 고정 차분 TCN·MobileNet 확인기 및 새 차분 TCN 3857파라미터 · 비인과 오프라인 모델 |
| 매칭 · 허용 오차 | 최대 개수 일대일 ±1/3/5초 · 주 지표 ±3초 · 독립 Hungarian 검산 |
| 예산 | 기존1fps 특징 캐시16편; 보정16조건×6그룹; 학습2조건×6fold×300step, seed193 · 의미 판독 프레임0장 |
| 기준선 · 상한 | 기존 AI tune8 선택 고정 TCN/MobileNet · 인간 간 일치 상한 미측정 |
| 비교 기준 | frozen_v3 기존 결과 그대로; 모델 고정 재현과 새 human-development-fitted 회차를 구분 |
| 개발 · 평가 분할 | 기노출 개발 자료 · known URL5그룹+unknown11편 한그룹의 LOGO · 독립 최종평가 미사용 |
| 코드 · 자료 | HEAD 6fb8d4ed3d28f5dd03a6e5895f0fd7e2eefd46c1 위 미커밋 작업본 · run별 protocol/source SHA · artifact_manifest.json · 로컬 원격 미공유 |
| 모델 · 비용 | 외부 API/agy/RunPod 호출0 · 로컬 CUDA 실행 · 외부 토큰0 · 금액 미측정 |

![검수 입력부터 개선 미확인 결정까지](figures/flow.svg)

**그림 1.** 수행한 단계다. 캐시 재생성을 새 원본 디코딩 평가로 부르지 않으며 후보를 운영 승격하지 않는다.

## 요약

쉽게 말하면: 개별 검수 체크와 기존 캐시를 확인한 뒤, 고정 모델의 결과를 재현하고 보정·소형 학습을 비교했다. 기존 MobileNet의 F1 50.26%보다 보정49.62%, 학습24.23/28.09%로 낮아 개선을 확인하지 못했다. 오류·중단 계보와 전체 결과를 남기고 추가 후보 확대를 멈춘다.

## 1. 질문과 범위

조율 -198에서 사용자의 연구 재개를 전달받았다. [과거 중단 기록](../20261026_S15P31E109-193_human_dev/research_stop.json)은 그대로 두고 새 resume event를 만들었다. 입력·라벨·체크박스·기존 결과를 수정하지 않았다. 과거 AI-only 연구는 역사적 비교이며 새 학습 정답으로 읽지 않았다. 원본16편 중8편은 LFS 포인터여서 실제 바이트 검증과 디코드를 수행하지 않았다.

## 2. 정답 자료

302구간 모두 개별 `reviewed:true`를 재확인했다. manifest CSV/review/audit SHA, 저자, 시각0.0011초 일관성, 특징16개 SHA 및 평가 mask가 원본 영수증과 일치한다. unchecked/모호한 검수 구간은 이번16편에서0개다. 다른 동일 저자의 예전 export를 독립 참조로 추가하지 않았다.

공유 내부 경계286개를 사용하고 clip 처음·끝은 제외한다. 같은 문구라도 명시된 내부 경계를 유지한다. gap은 negative로 만들지 않으며 이전/현재 frame PTS 전체 support가 검수 구간 합집합에 포함될 때만 평가한다. 개발 자료의 일관성 선별16/32와 과거 노출을 보존하고 최종평가 split을 열지 않았다.

실제 영상8편은 SHA를 다시 확인했다. 다음8편은 pointer oid/size만 검증해 실영상 검증과 구분했다. 전체 OID와 원본/라벨 경로다.

| 영상 OID | LFS pointer 상태인 원본 경로 | 확인한 사람 라벨 경로 |
|---|---|---|
{missing}

## 3. 방법과 비교 대상

| 방법 | 바꾼 것 | 선택 자료 |
|---|---|---|
| 고정 TCN/MobileNet | 없음 · 기존 score/경계 재현 | 과거 AI tune8 상태 유지 |
| 보정 LOGO | 두 score군×threshold4×NMS2/3초=16조건 | outer 그룹을 뺀 나머지 fit에서 in-sample F1 선택 |
| 새 TCN σ1/1.5 | 검수 경계 soft target 폭만 다른 두 head | outer 제외 fit만 학습·정규화·positive weight·threshold/NMS 선택 |

FP333/280 중 낮은 prominence FP는4/0개라 prominence 필터를 기각했다. FN96개 중 threshold 없는 peak도 없는 경우는 TCN7/MobileNet11개다. 이는 수치상 실패 분해이며 영상의 행동 원인을 사람처럼 판독한 결과가 아니다.

새 TCN은 차분92차원, 폭16, dilation1/2/4, 3857파라미터. seed193, FP32, AdamW lr0.001/weight_decay0.001, gradient clip5, 300step 고정이며 early stop은 없다. 학습은 검수 mask만 사용한다. fit 정규화와 soft positive mass 기반 가중치 cap8을 적용한다. threshold7×NMS2/3초의 선택도 fit in-sample이다. 탐색 P≥0.6/R≥0.4 조건을 우선하고 충족 시 F1, 미충족 시 precision×min(1,R/0.4), recall, 짧은 NMS, 높은 threshold로 정한다. 운영 승인 기준이 아니다.

## 4. 측정 방법

알려진 URL5개는 각각 한 그룹, 출처 미상11편은 보수적으로 한 그룹에 묶었다. outer 그룹은 학습과 파라미터 선택에서 제외하고 예측만 모았다. 표의 micro는 전체 held 예측의 TP/FP/FN을 합친 값이다. 그룹 macro는 각 그룹 F1의 산술평균이며11편 그룹과1편 그룹을 같은 비중으로 세므로 micro와 의미가 다르다. 출처 미상끼리 묶어도 진짜 독립성을 증명하지 못하며 known/unknown 간 미확인 중복 가능성이 남는다.

정답286개의 FN 분모를 유지했다. 짧은 구간3초 이하에 닿는 참조126개도 같은 매칭으로 누락을 센다. FP/분은 eligible1fps sample 수/60으로 나눈다. decode·encoder·IO·startup을 제외한 캐시 head 계산과 전체 파이프라인 속도를 구분했다.

## 5. 결과

| 방법 | P (%) | R (%) | F1 (%) | TP/FP/FN | FP/분 | 짧은 누락 (%) | 반복 수 · 범위 |
|---|---:|---:|---:|---|---:|---:|---|
{rows}

고정 TCN의 새 GPU 경계는16/16편 기존 출력과 일치했다. score 최대 절대차3.5762786865234375e-7로 bit-exact는 아니다. 단순 CUDA smoke, 실제 Conv1d 실행, 전체16편 frozen head 재생성 검증을 구분했다. MobileNet encoder/checkpoint를 새로 실행한 것은 아니며 기존 mobile score 캐시를 재평가했다.

| 방법 | 허용 오차 | P/R/F1 (%) | 반복 수 · 범위 |
|---|---|---|---|
{toltable}

| 방법 | 그룹 macro F1 (%) | 그룹 F1 범위 (%) | 반복 수 · 범위 |
|---|---:|---:|---|
{macro}

fold별 학습/held 규모·선택·예측수는 다음과 같다. soft target≥0.5 sample 비율은 학습 class 분포의 요약이며 정확한 soft mass/eligible 수/positive weight는 [fold_summary.json](fold_summary.json)에 있다. fold00은 출처 미상11편을 held로 두므로 fit5편·55경계만 남는다.

| 조건/fold | fit/held 편 | fit/held 초 | fit/held 경계 | fit positive 비율 | threshold/NMS초 | fit/held F1 (%) | held 예측수 |
|---|---:|---:|---:|---:|---|---|---:|
{foldtable}

12fold 학습시간 합계 {totaltime:.3f}초, torch 최대 allocated {maxmem/1048576:.2f}MiB. 이는 optimizer loop만 포함하며 모델 로드·fit threshold 선택·파일 저장을 제외한다. 실제 local RTX4050 Laptop6GB/torch2.7.1+cu128/CUDA12.8, FP32/TF32 disabled이며 과거5060 속도와 동등 비교하지 않았다. 전체 영상 RTF와 서비스 SLA는 미측정이다. 현재 GPU에 다른 desktop 프로세스가 있었고 배경 부하를 통제하지 않았다.

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 실제 관측과 한계 |
|---|---|---|
| 학습 fit점수와 held 격차 | 기타 | fold00 fit F1 87.62/85.44% 대 held19.94/24.50%; fit5편 규모·그룹 불균형·분포 차이·in-sample 선택 과적합 가설. 인코더나 구조 원인으로 확정하지 않음 |
| 낮은 FP와 큰 FN | 신호 무반응 | 학습 후보 FN235/220, 단순 FP 감소를 개선으로 표시하지 않음 |
| diagnostic_v1 | 기타 | 미복원 영상 pointer를 actual media SHA와 비교해 중단; failure/protocol/source 보존 |
| diagnostic_v2 | 기타 | ai_env CUDA smoke 통과 뒤 cuDNN native 로딩 오류 exit1; Python 예외 없음. 외부 사후 receipt 보존 |
| calibration_v1 | 기타 | nms_s 인자 연결 오류로 지표 생성 전 실패; source 보존, 수정한 calibration_v2 연결 |
| progress RUNNING 잔여 | 기타 | 마지막fold heartbeat는 RUNNING, completion/process exit0가 terminal 근거. summary에 별도 정정, 원본 heartbeat 보존 |

## 7. 다음 단계에 주는 것

현재 결론은 **개선 미확인·신규 후보 승격 보류**다. 조건 확대를 자동 반복하지 않는다. 다음 가설은 fit 규모를 늘리기 전에 동일 원본/촬영 그룹의 실제 출처를 정리하고, fit 내부 threshold 선택을 분리했을 때 과적합이 얼마나 줄어드는지 진단하는 것이다. 독립 최종평가를 사용해 선택하지 않는다. 별도의 사용자/조율 작업 범위가 정해지면 새 회차로 진행한다.

Spring -194에는 resume→입력 실패→native exit→환경 변경 새run→완료, 보정 실패/수정, 학습 fold checkpoint와 stale progress/terminal 구분을 전달했다. event는 원본 artifact/hash를 가리킨다. 모델 학습 checkpoint는 완료 fold 증거이며 RNG/dataloader 포함 재개 호환성·프로세스 crash 복구는 검증하지 않았다. 이번 실행은 restart-only다.

## 8. 한계

일관성 선별·기노출 개발16편이며 팀 합의 정답이나 독립 최종 성능이 아니다. 모델은 미래 문맥을 사용하는 비인과 오프라인 TCN이라 실시간 모델로 표시하지 않는다.1fps 해상도·정답 문구의 내부 경계 정의·작은 fit·미상 출처를 함께 고려해야 한다. 두 후보 각각 seed1개로 seed 분산을 측정하지 않았다. 데이터로 고른 방법군을 같은 개발 자료에서 살펴본 추가 노출도 있으므로 LOGO만으로 무편향 최종평가라고 주장하지 않는다.

원본8편은 포인터뿐이고 feature extraction을 재실행하지 않았다. 기존 생성 receipt와 OID/해시 연결은 확인했으나 포인터 상태 영상의 실제 바이트를 새로 검증한 것은 아니다. MobileNet GPU 재추론, 전체 디코딩/모델 pipeline, 완전 재개, 운영배포, 비용 청구 검증은 미실행이다. 커밋/push/MR도 없다.

## 9. 재현

로컬 가용 환경은 `C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe`다. 다른 PC에서는 snapshot의 버전·device를 확인한다. 설치를 강요하거나 전역 환경을 바꾸지 않는다. 아래 `<새ID>`는 실행 시 아직 없는 ID로 바꾼다. 같은 run 디렉터리는 거절한다.

```powershell
python launch.py --python C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe --phase diagnose --run 새진단ID
python launch.py --python C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe --phase compare --run 새보정ID --parent diagnostic_v3
python launch.py --python C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe --phase train --run 새학습ID --parent calibration_v2
python verify.py
```

실행당 run.py와 사용한 역사적 pure 함수 source를 복사하고 training_protocol은 train_heads.py SHA를 고정한다. [artifact_manifest.json](artifact_manifest.json)에 checkpoint12개/score12개 및 protocol/receipt 해시가 있다. [verification.json](verification.json)은 독립 Hungarian으로5결과군×3허용오차의 per-video TP/FP/FN을 검산하고12fold의 fit/held group 분리·checkpoint/score SHA를 검사해 PASS했다. fresh checkpoint 재추론·재개 검증을 뜻하지 않는다.

## 10. 정정 이력

| 날짜 | 변경 | 이유·영향 |
|---|---|---|
| 2026-10-26 | 새 resume event와 전용 폴더 | 과거 paused 원본 유지, 새 실행과 연결 |
| 2026-10-26 | 기본 CPU torch 관측→기존 CUDA 환경 확인 | 초기 관측은 사실로 보존; 실제 선택환경을 별도 기록 |
| 2026-10-26 | actual media/pointer 검증 분리 | 캐시 범위로 제한; 원본 decode 검증 주장 없음 |
| 2026-10-26 | ai_env native 종료→computer_vision 재시도 | 환경 변경, 실패원문/소스 보존; 성공run만 덮어쓰기 금지 |
| 2026-10-26 | calibration 인자 수정 후 v2 | 실패run·diff 및 새 protocol/source 보존 |
| 2026-10-26 | stale progress를 terminal 근거로 정정 | 원본 RUNNING heartbeat 삭제 없이 summary에 기록 |
'''
(H/'report.md').write_text(report,encoding='utf-8')
(H/'README.md').write_text('''# 검수 개발 자료의 제한된 모델 개선 비교

Jira S15P31E109-193 · 대표 Story -31 · Epic S1. [보고서](report.html)와 [원고](report.md), [회차 상태](summary.json), [검산](verification.json)을 확인한다.

고정모델 캐시/TCN CUDA 재현 완료, 보정 및 새 GPU 학습2조건 개선 미확인. 연구 전체 완료나 운영 승격이 아니다. 외부 API/agy/RunPod 호출0. 원본·검수 체크 변경0. 새 자료는 개별 reviewed:true만 사용했다.

과거 human_dev/research_stop.json을 보존하며 새 resume event로 연결했다. runs/diagnostic_v1과v2, calibration_v1은 실패 원본이다. diagnostic_v3, calibration_v2, trained_v1은 제한 phase 완료다. 같은 run ID는 재사용하지 않는다.

검증범위: 기존 특징16편과 참조 해시/마스크 재검증, actual media SHA8편·LFS pointer oid/size8편, 고정 TCN GPU 경계16/16 일치, LOGO 보정/학습. 새 원본 디코드·독립 최종평가·전체 RTF·checkpoint 재개 검증 없음.

fold checkpoint는 완료fold 증거이며 restart-only다. 진행 heartbeat RUNNING은 terminal 신호가 아니며 summary.json이 완료/process 영수증을 연결한다. artifact_manifest.json에 checkpoint/score12쌍과 protocol identity가 있다. 커밋/push/MR 미실행, 로컬 미공유.
''',encoding='utf-8')
(H/'config.yaml').write_text(json.dumps({'jira':'S15P31E109-193','reference':'reviewed:true personal development16','grouping':'5 known URL groups + one unknown11 group','fixed_comparison':'human_dev/runs/frozen_v3','calibration_configs':16,'train_sigmas_s':[1,1.5],'train_steps':300,'seed':193,'precision_floor_proposal':.6,'recall_floor_proposal':.4,'final_test':False,'promotion':False,'api_calls':0,'runpod_calls':0},indent=2),encoding='utf-8')
print('WROTE_REPORT',len(folds),'folds',totaltime,'train seconds')
