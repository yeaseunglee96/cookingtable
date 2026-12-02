"""Check all saved predictions, paired group uncertainty, and render report input."""
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
import run

H = Path(__file__).resolve().parent
R = H.parents[2]
out = H/'runs/consensus_v2'
read = run.core.read
dump = run.core.dump
r = read(out/'results.json')
allc = read(out/'all_candidates.json')
checks = 0
for c in allc:
    for row in c['result']['per_clip']:
        for t in (1,3,5):
            assert run.independently_count(row['predictions_s'],row['references_s'],t) == [row['metrics'][str(t)][k] for k in ('tp','fp','fn')]
            checks += 1
assert allc[0]['result']['micro'] == r['baseline']['mobile']
old = {x['id']: x for x in allc[0]['result']['per_clip']}
keys = ('tp','fp','fn')
groups = []
for f in r['folds']:
    before = np.sum([[old[i]['metrics']['3'][k] for k in keys] for i in f['held_ids']],axis=0)
    after = np.sum([[x['metrics']['3'][k] for k in keys] for x in f['held']['per_clip']],axis=0)
    groups.append({'group':f['group'],'before':before.tolist(),'after':after.tolist(),'selected':f['selected']})
def f1(x):
    tp,fp,fn = x
    return float(2*tp/(2*tp+fp+fn)) if 2*tp+fp+fn else 0.
rng = np.random.default_rng(193)
deltas = []
for _ in range(5000):
    sample = rng.integers(0,len(groups),len(groups))
    a = np.sum([groups[n]['after'] for n in sample],axis=0)
    b = np.sum([groups[n]['before'] for n in sample],axis=0)
    deltas.append(100*(f1(a)-f1(b)))
ci = np.quantile(deltas,[.025,.975]).tolist()
verification = {'at':run.core.now(),'candidate_assignment_checks':checks,'normalized_control_equal':True,
                'paired_group_bootstrap':{'seed':193,'replicates':5000,'delta_f1_pp_95_percentile':ci,
                'limitation':'Only6historically exposed groups, unequal sizes; descriptive sensitivity, not independent confirmation.'},
                'groups':groups,'v1_addendum':'Preflight v1 verified label/cache identities, not original media bytes. Legacy loader emitted media_status full_sha256_verified with media_sha256:null when verify_media=False; that status is incorrect. v2 reran actual media SHA/LFS identity checks. Scores match v1.'}
assert read(H/'runs/consensus_v1/results.json')['pooled_held'] == r['pooled_held']
dump(H/'verification.json',verification)
for name,media in [('consensus_v1',False),('consensus_v2',True)]:
    source=(H/'runs'/name/'executed_source.py').read_bytes()
    assert hashlib.sha256(source).hexdigest() == read(H/'runs'/name/'protocol.json')['source_sha256']

(H/'figures').mkdir(exist_ok=True)
labels=[('개별 검수 확인','16편 · 302구간'),('점수 합의 비교','6후보 · 고정 대조2'),('출처별 제외 검증','6그룹 · 경계286개'),('검산과 인계','F1 +0.60pp · 개발 진단')]
svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 150"><title>검수 자료의 점수 합의 비교</title><desc>검수와 해시를 확인한 뒤 여섯 점수 합의 후보를 출처별 제외 비교하고 검산한다.</desc><defs><marker id="consensus-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#8050b9"/></marker></defs><g font-family="Pretendard,sans-serif" text-anchor="middle" fill="#302638">'
for n,(a,b) in enumerate(labels):
    x=10+n*250
    svg+=f'<g data-step="{n+1}" data-label="{a}"><rect x="{x}" y="20" width="225" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{x+112}" y="60" font-size="20">{a}</text><text x="{x+112}" y="99" font-size="16">{b}</text>'
    if n<3:svg+=f'<path class="flow-line" d="M{x+225} 75H{x+247}" stroke="#8050b9" marker-end="url(#consensus-arrow)"/>'
    svg+='</g>'
(H/'figures/flow.svg').write_text(svg+'</g></svg>','utf-8')
def pct(v):return f'{v*100:.2f}%'
table=[]
for name,m in [('고정 TCN',r['baseline']['baseline']['3']),('고정 MobileNet',r['baseline']['mobile']['3']),('그룹별 선택 합의',r['pooled_held']['3'])]:
    table.append(f"| {name} | 0 (캐시 재사용) | {pct(m['precision'])} | {pct(m['recall'])} | {pct(m['f1'])} | {m['tp']}/{m['fp']}/{m['fn']} | 1회 · 16편 |")
group_table=[]
for g in groups:group_table.append(f"| {g['group']} | {str(g['selected'])} | {100*(f1(g['after'])-f1(g['before'])):+.3f}pp |")
media=read(out/'input_checks.json')
status={s:sum(x['media_status']==s for x in media) for s in {x['media_status'] for x in media}}
dump(H/'summary.json',{'jira':'S15P31E109-193','run':'consensus_v2','state':'BOUNDED_ROUND_COMPLETE','pooled_held':r['pooled_held'],'verification':verification,'media_checks':status,'promotion':False,'remaining':['Next hypothesis not run','Shared index and reader unchanged due another-session claims','Publication pending']})
md=f'''# 두 경계 모델의 점수 합의가 검수 개발 자료에서 도움이 되는가?

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | Codex · 2026-10-27 · 개발 진단 완료 · 제안(팀 결정 전) |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S1 / S15P31E109-1 |
| 질문 | 고정 TCN·MobileNet 점수 합의로 정밀도와 재현율을 함께 보전할 수 있는가 |
| 대상 | 검수 개발16편 · 302구간 · 경계286개 |
| 정답 성격 | B 개인 사람 검수 · human_reviewed_personal · 개별 reviewed:true 확인 |
| 평가 층 | 후보 위치 |
| 판독 주체 | 저장된 고정 TCN Head·MobileNet verifier 점수 · 새 모델 호출 없음 |
| 매칭 · 허용 오차 | 최대 개수 일대일 매칭 · ±1/3/5초 |
| 예산 | 후보6조건 + 고정 대조2조건 · 새 판독 프레임0장/분 |
| 기준선 · 상한 | 고정 MobileNet 비교 기준 · 고정 TCN 대조 · 상한 없음 |
| 비교 기준 | reviewed_resume 및 human_dev/runs/frozen_v3 · 같은 입력과 마스크 |
| 개발 · 평가 분할 | 출처6그룹 leave-one-group-out · 과거 노출 개발 자료 |
| 코드 · 자료 | run.py 작업본 SHA는 runs/consensus_v2/protocol.json · 실행코드 커밋 전 작업본, executed_source.py 보존 |
| 비용 · 시간 | 외부 API·RunPod 호출0 · 로컬 전기비 미측정 · 캐시 비교와 파일 SHA 검사 {r['elapsed_s']:.3f}초 |

![실험 흐름](figures/flow.svg)

**그림 1.** 이번 회차의 검수 확인·후보 비교·출처 분리·검산 순서. 실시간 실행 상태를 뜻하지 않는다.

## 요약

**쉽게 말하면:** 기존 두 모델이 같은 위치를 지지하는 정도를 섞어 보았다. 출처별로 후보 선택 자료와 점수 산출 자료를 분리한 결과 F1은 50.26%에서 50.86%로 소폭 올랐다. 작은 개발 자료의 결과이므로 운영 모델은 교체하지 않는다.

- **±3초 TP +2 / FP -3 / FN -2.** 정밀도40.43→40.94%, 재현율66.43→67.13%.
- **출처 그룹 재표집의 F1 차이 95% 구간은 {ci[0]:+.3f}~{ci[1]:+.3f}pp.** 독립 최종평가가 아니며 작은6그룹의 기술적 민감도 분석이다.
- **제안 (팀 결정 전):** 다음 가설은 출처별 회귀 사례부터 조사한다. 합의 후보를 자동 운영 반영하지 않는다.

## 1. 질문과 범위

기존 고정 특징과 점수의 상보성만 바꾼 제한 회차다. [이전 검수 실험](../20261026_S15P31E109-193_reviewed_resume/README.md)의 입력을 읽기 전용으로 사용했다. AI100·과거 노출4·최종6·새 유료 호출은 이번 실행 대상이 아니다.

## 2. 정답 자료

| 정답 세트 | 영상 | 경계 | 분당 경계 | 성격 |
|---|---:|---:|---|---|
| 개인 검수 개발 | 16 | 286 | 본회차 미집계 | B 개인 사람 검수 |

각 구간의 개별 reviewed:true, 작성자, CSV/JSON 일치, 원본 OID, 참조·특징 SHA를 확인했다. 경계는 검수 구간 간 접합 시점이며 기존 유효 지원 마스크를 그대로 사용했다. 미검수·모호한 입력 검출0, 원본 이상치 수정0. 출처 불명11편은 독립이라고 가정하지 않고 한 그룹에 넣었다. 원본 현재 검사: {json.dumps(status,ensure_ascii=False)}. 포인터는 실제 영상 바이트 검증이 아니다.

## 3. 방법과 비교 대상

| 이름 | 무엇을 하는가 | 역할 |
|---|---|---|
| 고정 MobileNet | 동결 임계값0.25·NMS3초 | 비교 기준 |
| 고정 TCN | 과거 고정 임계값 사용 | 대조 |
| 점수 합의 | 각 고정 임계값으로 나눈 점수의 산술/기하 평균, TCN 가중치0.25/0.5/0.75 | 제안 |

바꾼 요인은 결합 규칙6개다. 모델·특징·참조·마스크·임계값 선택 원천은 고정했다. 각 외부 fold의 나머지 그룹에서 MobileNet 대비 precision과 recall 모두 감소하지 않는 후보 중 F1이 높은 것을 고르고, 없으면 원래 MobileNet을 쓴다. 점수를 낼 그룹의 라벨은 그 그룹의 선택에 사용하지 않는다. 사전학습 원천의 출처 중복까지 배제한 실험은 아니다.

## 4. 측정 방법

평가 층은 후보 위치다. 실제 모델의 캐시 점수에서 경계를 산출하며 새 의미 판독은 없다. 최대 개수 일대일 매칭과 ±1/3/5초를 사용했다. precision=TP/(TP+FP), recall=TP/(TP+FN), F1은 조화평균이다. 원래 단위인 새 판독0장을 분당 판독0장으로 표기했으며 기존 특징 생성비는 포함하지 않는다. 후보 전체336개, 선택 결과48개 경계 매칭을 독립 Hungarian 방식으로 검산했다.

## 5. 결과

| 방법 | 분당 판독 프레임 | 정밀도 | 재현율 | F1 | TP/FP/FN | 반복 수 · 범위 |
|---|---:|---:|---:|---:|---|---|
{chr(10).join(table)}

같은 참조286개에서 ±3초 F1 +0.596pp다. 고정 대조 경계는 원래 캐시와 모두 같았다. 출처별 선택은 다음과 같다.

| 제외 출처 | 선택 | 해당 출처 F1 변화 |
|---|---|---:|
{chr(10).join(group_table)}

정밀도·재현율·F1의 pooled 방향은 모두 개선됐으나 작은 변화만으로 일반화를 입증할 수 없다. 전체 ±1/5초 수치는 results.json에 보존했다.

## 6. 무엇을 놓쳤나 (사례)

선택 결과에는 FN94개·FP277개가 남았다. 이번 회차는 영상 시각 검토를 수행하지 않아 실제 조리 사건·원인별 비율은 미측정이다. results.json의 영상 OID·review_path·missed_s·false_positives_s로 사례를 추적한다. 원인 분류는 기타(캐시 점수와 매칭만 검토, 시각적 원인 미판정)로 남기며 라벨 오류를 추정하지 않는다.

## 7. 다음 단계에 주는 것 (제안)

S1 후보 개선 진단과 출처별 결과를 전달한다. S2/S3/S4 운영 입력 계약은 바꾸지 않았다. 다음 유한 회차에서는 회귀 출처의 FP·FN을 검토해 별도 가설과 예산을 고정한다. 팀의 운영 채택 결정은 미실행이다.

## 8. 한계

일관성을 기준으로 과거 선택한 개발16편의 개인 검수이며 팀 합의 정답이 아니다. 모든 자료는 이미 노출됐다. 6그룹 크기가 불균형하고 출처 불명11편이 한 그룹이다. 1회 결정론적 캐시 비교이며 GPU 재학습·원본 디코드·encoder 재현·전체 RTF·독립 최종평가는 미실행이다. 0.65초였던 v1은 미디어 바이트를 검사하지 않았고, v2는 원본 SHA/LFS 포인터를 실제 검사해 8.95초가 걸렸다. 두 회차의 점수는 같다. 기존 로더의 v1 미디어 상태 오표기는 verification.json에 정정했다.

## 9. 재현

```sh
python experiments/boundary_detection/20261027_S15P31E109-193_score_consensus/run.py --run 새실행ID
python experiments/boundary_detection/20261027_S15P31E109-193_score_consensus/summarize.py
```

기존 실행ID는 덮어쓰지 않는다. summarize.py는 보존된 v1/v2를 검산하는 보고서 생성기다.

| 항목 | 값 |
|---|---|
| 입력 해시 | runs/consensus_v2/input_checks.json · protocol.json · frozen_v3/protocol.json |
| 설정 파일 | run.py의 유한6조건 · runs/consensus_v2/protocol.json |
| 결과 위치 | runs/consensus_v2/results.json · verification.json |
| 검산 | 384개 독립 매칭 검사, 입력 전후 SHA 동일, 동결 대조 동일 |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-27 | v1 미디어 검사 범위 | 기존 로더가 검사를 생략해도 full_sha256_verified 상태를 기록함 | v1 상태 정정, v2 실제 검사 재실행, 점수 동일 |
'''
(H/'report.md').write_text(md,'utf-8')
print(json.dumps({'assignment_checks':checks+48,'bootstrap_ci_pp':ci,'media':status},ensure_ascii=False))
