"""Separate union-family report; expose validation gain and pooled P loss together."""
from pathlib import Path
import json
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def pct(v):return f'{100*v:.2f}%'
v=read(H/'runs/linear_union_verification_v1/verification.json');assert v['status']=='PASS';results=read(H/'runs/linear_union_v1/results.json');old=read(H/'runs/frozen_compare_v2/results.json')['strict'];table=read(H/'runs/linear_union_v1/validation_candidates.json');sel=read(H/'runs/linear_union_v1/selection_freeze.json')['selected']
grid='\n'.join(f'| {x["lambda"]} | {x["threshold"]} | {x["added"]} | {x["micro"]["3"]["tp"]} | {x["micro"]["3"]["fp"]} | {x["micro"]["3"]["fn"]} | {pct(x["micro"]["3"]["precision"])} | {pct(x["micro"]["3"]["recall"])} | {pct(x["micro"]["3"]["f1"])} | {"충족" if x["feasible"] else "불충족"} | 1회 |' for x in table)
comparison='\n'.join(f'| {scope} · {name} | {m["tp"]} | {m["fp"]} | {m["fn"]} | {pct(m["precision"])} | {pct(m["recall"])} | {pct(m["f1"])} |' for scope in ('validation','train','all_development') for name,m in [('기존Mobile',old[scope]['mobile']['micro']['3']),('학습score추가',results[scope]['micro']['3'])])
svg='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 210" font-family="Pretendard,sans-serif"><title>학습score추가후보결합의이득과한계</title><desc>기존Mobile예측을모두유지하고15개결합을검증19에서선택한다.6개가검증조건을충족하지만전체개발125정밀도는감소했다.</desc>'''
for k,(title,detail) in enumerate([('원예측 보존','Mobile 전부 + 3초넘는새후보'),('15개 조합','고정3score×5threshold,학습0'),('검증19 조건통과','P58.05% · R26.68% · F36.56%'),('개발125는교환','P63.58→63.06% · 운영채택0')],1):
 x=15+300*(k-1);svg+=f'<g data-step="{k}" data-label="{title}"><rect x="{x}" y="30" width="270" height="135" rx="12" fill="#faf7fd" stroke="#a58bbb"/><text x="{x+135}" y="83" text-anchor="middle" font-size="23" fill="#57316f">{title}</text><text x="{x+135}" y="123" text-anchor="middle" font-size="15" fill="#53455b">{detail}</text></g>'
 if k<4:svg+=f'<path class="flow-line" d="M{x+272} 97H{x+297}" stroke="#a58bbb" stroke-width="2"/>'
svg+='</svg>';(H/'figures/linear_union_flow.svg').write_text(svg,'utf-8')
md=f'''# 학습score는 기존 Mobile 예측을 보존할 때 도움이 되는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · 유한 결합회차 검증 완료·개발 tradeoff·운영 미채택 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 후속 |
| 질문 | 단독18D가 실패했어도 고정 Mobile에 먼 후보만 추가하면 상호 보완적인가 |
| 대상 | 초기125클립/96원본; 선택19/19원본·학습106은 기술적 보고만·과거4 제외 |
| 정답 성격 | D 미검수 AI 참조 · unreviewed_ai_only · 개별 reviewed:false 보존 |
| 평가 층 | 경계 후보 위치·AI 참조 일치도 |
| 판독 주체 | 고정 Mobile 예측 + 이미 학습된18D3모델 score; 이번 optimizer/encoder 실행0 |
| 매칭 · 허용 오차 | 최대개수 일대일 ±1·3·5초; 선택 ±3초 |
| 예산 | 기존1Hz=분당60장 cache·추가 프레임판독0·3score×5threshold=15조합 |
| 기준선 · 상한 | frozen Mobile·동일common지원; 초기125 완화3초관측상한50.84% |
| 비교 기준 | 초기125 고정 Mobile·같은 refs5008·같은 마스크·같은3초 매칭 |
| 개발 · 평가 분할 | 검증19만선택·동일19반복노출; 독립평가 아님; 과거4 최적화/평가 제외 |
| 코드 · 자료 | 실행 전 source b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039 · linear_union_freeze.json · 실행시blob일치assert |
| 모델 · 비용 | 새학습/미디어decode/다운로드/API/paid/서버변경0 |

![고정 예측과 추가 후보의 결합](figures/linear_union_flow.svg)

**그림 1.** 검증 선택 조건 통과와 전체 개발 정밀도 감소를 동시에 보고합니다.

## 요약

**쉽게 말하면:** 기존 예측을 지키고 새 후보만 더하면 검증19에서는 정밀도와 재현율이 함께 올랐습니다. 하지만 전체125에서는 정밀도가 내려가고 헛방도 늘었습니다. 반복 노출한 개발 자료의 조건부 개선이므로 운영 채택이나 일반화 성과로 부르지 않습니다.

- 검증15조합 중6개가 사전 P/R유지·엄격F1증가 조건을 만족했습니다. 선택은 λ0.01/threshold0.65입니다.
- 검증19 Mobile142/104/439(P57.72/R24.44/F34.34%)→결합155/112/426(P58.05/R26.68/F36.56%)입니다.
- 전체125 Mobile1196/685/3812(P63.58/R23.88/F34.72%)→결합1260/738/3748(P63.06/R25.16/F35.97%)입니다. 순TP+64와FP+53이 함께 늘었습니다.
- **제안 (팀 결정 전):** 운영 미채택. 추가117후보의 회복/헛방과 기존 매칭 재배치를 별도 진단해 다음 가설을 정합니다.

## 1. 질문과 범위

[단독18D 회차](short_linear_report.html)의0/15 조건실패를 바꾸지 않았습니다. 다른 질문의 새run에서 같은3score를 고정해 Mobile 예측과의 상호보완성만 확인했습니다. 전 회차15개와 이번15개로 두 가족에서만30정책을 같은 검증19에 확인했으며 프로젝트 전체 탐색 수를 뜻하지 않습니다.

## 2. 정답 자료

| 정답 세트 | 영상 | 경계 | 분당 경계 | 성격 |
|---|---:|---:|---|---|
| 초기개발125 | 96원본/125클립 | point-valid5008 | 약4.47개·1120.53분 기준 | D 미검수 AI 참조 |
| 검증19 | 19원본/19클립 | point-valid581 | 약3.80개·152.85분 기준 | 반복노출 개발선택 |

closed unknown·원본·라벨·reviewed:false·해시를 유지했습니다. 과거4 특성·target·score 코호트는 조립하지 않았습니다. 공식 최종6 registry는 미확인이며 비중복을 보장하지 않습니다.

## 3. 방법과 비교 대상

| 이름 | 무엇을 하는가 | 역할 |
|---|---|---|
| frozen Mobile | 기존 예측을 그대로 사용 | 비교 기준 |
| linear union | 기존 예측전부 + 모든기존예측에서3초초과한18Dpeak | 제안 |
| 완화 오라클 | common유효표본을모두내고매칭·피크/NMS무시 | 상한 |

학습score·threshold15개 외의 변화는 없습니다. 기존 Mobile 예측 삭제·재가중·새 학습은 없습니다. validation19에서 P/R이 baseline이상이고 F1이 엄격히 커야 하며, F1/FP/추가개수/L2/threshold 순으로 동률을 해소했습니다. 선택freeze 후 train/all125를 계산했습니다.

## 4. 측정 방법

모든 방법에 같은 common i-11..i+8 전체 지원을 적용했습니다.17604/67277표본=26.1664%, point-valid5008전체를 FN 분모에 유지합니다. ±3초 완화 관측 상한은2546/5008=50.8387%이며 실제모델 성능이 아닙니다. 기존FP가 남는 원예측보존 규칙이므로 추가 회복과FP증가를 함께 봅니다.

## 5. 결과

| 분할 · 방법 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 |
|---|---:|---:|---:|---|---|---|
{comparison}

| L2 | threshold | 추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
{grid}

정책은 검증19에서만 선택했습니다. 전체125의 F1상승과 정밀도감소는 선택 이후의 기술적 관찰입니다. 전체 정밀도가 감소했으므로 검증상승을 전반적인 무손실 개선으로 설명하지 않습니다.

## 6. 무엇을 놓쳤나 (사례)

추가후보는 전체117개, 검증에서는21개입니다. 실제 deterministic ±3초 AI매칭 회계는 전체추가66매칭/51미매칭이고 기존예측2개가매칭을잃어 순TP+64/FP+53입니다. 검증에서는 추가14매칭/7미매칭·기존1매칭변경으로 순TP+13/FP+8입니다. 순차이와 개별후보판정을 구분하며 사람정답의 의미판정이 아닙니다. train-only12사례 metadata목록을 만들었지만 아직 프레임을 관찰하지 않았고 특정 조리 행동을 원인이라고 단정하지 않습니다.

## 7. 다음 단계에 주는 것 (제안)

운영 채택하지 않습니다. 원예측보존·추가거리·매칭 재배치와 원본별 교환을 별도로 진단한 뒤 추가 가설을 고릅니다. 이번15정책은 완료로 닫고 점수가 좋아질 때까지 threshold나마스크를 늘리지 않습니다.

## 8. 한계

같은19를 반복 탐색했으므로 선택 편향이 있습니다. AI 참조는 사람 정답이 아니며 source original 분리는 독립 주방 보증이 아닙니다. 현재검증P58.05/R26.68%는 단지기존Mobile대비유지조건을충족한 것이며 출시수준·절대목표달성을뜻하지 않습니다. precision/recall tradeoff·지원 제한·공식final registryunknown을 유지합니다.

## 9. 재현

```powershell
python experiments/boundary_detection/20261026_S15P31E109-200_ai100/linear_union.py --run linear_union_v1 --code-commit b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039
python experiments/boundary_detection/20261026_S15P31E109-200_ai100/verify_linear_union.py
```

존재하는run은 덮어쓰지 않습니다.

| 항목 | 값 |
|---|---|
| 입력 해시 | 부모score3개·기준선raw/결과·source SHA를 linear_union_freeze.json에 고정 |
| 설정 파일 | linear_union_freeze.json |
| 결과 위치 | runs/linear_union_v1·runs/linear_union_verification_v1 |
| 검증 | 검증Hungarian855행·선택125매칭375행·mask125·원예측보존·추가거리·선택기준 PASS |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 단독실패와결합분리 | 서로다른질문의유한회차 | standalone실패원본·기준유지,새run만실행 |
| 2026-10-26 | 회복/헛방집계 표현 | 일대일매칭재배치가능 | 순TP/FP차이와개별추가후보판정을구분 |
'''
(H/'linear_union_report.md').write_text(md,'utf-8');print('UNION_REPORT_WRITTEN')
