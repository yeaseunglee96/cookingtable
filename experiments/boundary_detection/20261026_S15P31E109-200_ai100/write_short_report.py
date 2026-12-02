"""Report the failed finite family; never replace the prior129 comparison."""
from pathlib import Path
import json
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def pct(v):return f'{100*v:.2f}%'
v=read(H/'runs/short_linear_verification_v1/verification.json');assert v['status']=='PASS'
a=read(H/'runs/short_linear_v1/validation_candidates.json');best=max(a,key=lambda x:x['validation_micro']['3']['f1']);base=read(H/'runs/short_linear_v1/selection_freeze.json')['baseline_validation'];train=read(H/'runs/short_linear_v1/training_receipts.json');cov=v['coverage']['all_development']
table='\n'.join(f'| {x["lambda"]} | {x["threshold"]} | {x["validation_micro"]["3"]["tp"]} | {x["validation_micro"]["3"]["fp"]} | {x["validation_micro"]["3"]["fn"]} | {pct(x["validation_micro"]["3"]["precision"])} | {pct(x["validation_micro"]["3"]["recall"])} | {pct(x["validation_micro"]["3"]["f1"])} | 불충족 | 1회 |' for x in a)
svg='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 210" font-family="Pretendard,sans-serif"><title>고정18차원 분류기의 유한 실패 실험</title><desc>과거4를 제외하고125개 고정특성에서18차원만 요약해3개 모델을학습하고19검증클립15정책을확인했으나정밀도재현율동시조건을만족하지못했다.</desc>'''
for k,(title,detail) in enumerate([('고정18차원','Mobile576 · 차분45 → 전후2초'),('학습106클립','77원본 · 19파라미터 · 600step'),('검증19클립','19원본 · L2×threshold=15정책'),('조건 충족0개','기존 Mobile 유지 · 운영승격0')],1):
 x=15+(k-1)*300;svg+=f'<g data-step="{k}" data-label="{title}"><rect x="{x}" y="30" width="270" height="135" rx="12" fill="#faf7fd" stroke="#a58bbb"/><text x="{x+135}" y="83" text-anchor="middle" font-size="24" fill="#57316f">{title}</text><text x="{x+135}" y="123" text-anchor="middle" font-size="15" fill="#53455b">{detail}</text></g>'
 if k<4:svg+=f'<path class="flow-line" d="M{x+272} 97H{x+297}" stroke="#a58bbb" stroke-width="2"/>'
svg+='</svg>';(H/'figures/short_linear_flow.svg').write_text(svg,'utf-8')
md=f'''# 짧은 문맥18차원 분류기는 기존 정밀도와 재현율을 함께 지키는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · 유한 회차 완료·가설 조건 실패·기존 모델 유지 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 후속 |
| 질문 | 고정 임베딩을 작은 분류기로 학습하면 기존 MobileNet의 검증 P/R을 함께 유지하는가 |
| 대상 | 초기 개발125클립/96원본, 학습106/77원본·검증19/19원본; 과거4 최적화 제외 |
| 정답 성격 | D 미검수 AI 참조 · unreviewed_ai_only · reviewed:false 불변 |
| 평가 층 | 경계 후보 위치·AI 참조 일치도 |
| 판독 주체 | 고정 Mobile576·차분45에서18D 요약 후19파라미터 logistic; encoder 학습 없음 |
| 매칭 · 허용 오차 | 최대 개수 일대일 ±1·3·5초; 선택 ±3초 |
| 예산 | 기존1Hz=분당60장 cache만 재사용·추가 프레임판독0·3모델×600step·15검증정책 |
| 기준선 · 상한 | 고정 Mobile validation P{pct(base['precision'])}/R{pct(base['recall'])}/F{pct(base['f1'])}; 완화 관측 상한 별도 |
| 비교 기준 | 기존125 고정 비교의 validation19·동일 common 지원 마스크 |
| 개발 · 평가 분할 | source original 교집합0; validation19는 반복 노출 개발 선택용, 독립 최종평가 아님 |
| 코드 · 자료 | 실행 전 source commit f690a22b0fd24c0eac466bc5fce0928fdf5bc5c8 · short_linear_freeze.json · 실행시blob일치assert |
| 모델 · 비용 | 로컬 FP32 CUDA·API/새다운로드/미디어decode/서버변경0 |

![유한 학습과 선택 실패 흐름](figures/short_linear_flow.svg)

**그림 1.** 결과가 좋은 방향으로 범위를 넓히지 않고 사전 고정한3모델·15정책에서 멈췄습니다.

## 요약

**쉽게 말하면:** 작은 분류기는 경계를 더 많이 찾았지만 헛방도 크게 늘었습니다. 기존 모델의 정밀도와 재현율을 모두 지키는 조건을 만족한 정책은 없어서 기존 MobileNet을 유지합니다. 새 모델의 실패와 모든 후보 결과도 같은 MR에 보존합니다.

- **검증15정책 중 사전 조건 충족0개입니다.** selected:null, frozen MobileNet fallback입니다.
- 가장 큰 검증 F1을 보인 λ0.001/threshold0.35는 P48.42/R29.09/F36.34%, TP169/FP180/FN412입니다. 기준선 P57.72/R24.44/F34.34%, TP142/FP104/FN439 대비 정밀도 약9.30pp 감소로 탈락했습니다. 이 정책을 선택 모델로 부르지 않습니다.
- **제안 (팀 결정 전):** 운영 채택하지 않고, 높은 재현율의 추가 후보가 기존 모델과 상호 보완적인지는 다른 사전 고정 회차에서만 확인합니다.

## 1. 질문과 범위

[이전129/100 고정 비교](method_report.html)를 바꾸지 않은 새run입니다. 고정 표현 위의 작은 분류기가 효과적일 수 있다는 [Tian 등 RFS 원문](https://arxiv.org/html/2003.11539v2)의 abstract·introduction·3.1/3.2를 확인했습니다. 원 논문은 이미지 few-shot 분류이며 이번 작업은 시간 대비18D를 쓰는 AI경계 적용입니다. 논문 재현·self-distillation·encoder fine-tuning은 하지 않았습니다.

## 2. 정답 자료

| 정답 세트 | 영상 | 경계 | 분당 경계 | 성격 |
|---|---:|---:|---|---|
| 개발125 | 96원본/125클립 | point-valid5008 | 약4.47개·전체1120.53분 기준 | D 미검수 AI 참조 |
| 검증19 | 19원본/19클립 | point-valid581 | 약3.80개·152.85분 기준 | 반복 노출 개발 선택용 |

최신 manifest·project/CSV·closed unknown guard·review flag를 보존했습니다. 공통 supervision JSON은 전체129 metadata를 파싱하지만 과거4의 특성·target·score는 조립하지 않고 normalization·학습·선택·평가에 사용하지 않습니다. scope addendum을 별도 기록했습니다. 공식 최종6 registry가 미확인이므로 비중복을 보장하지 않고 최종평가로 부르지 않습니다.

## 3. 방법과 비교 대상

| 이름 | 무엇을 하는가 | 역할 |
|---|---|---|
| 기존 Mobile | 고정 TCN 후보와 임베딩MLP·고정 threshold | 비교 기준 |
| short linear | 변화량/미분2열+차분2초8열+임베딩2초8열의 linear sigmoid | 제안 |
| 관측 오라클 | 유효 표본을 모두 후보로 내고 최대 개수 매칭·피크/NMS 무시 | 상한 |

TCN score 두 열은 새18D에서 제외해 새 분류기는 TCN을 호출하지 않습니다. train native-valid38374표본·target mass3207로만 mean/std와 positive weight10.9657을 계산했습니다. L2 세 값과threshold 다섯 값 외의 탐색·step 연장·학습 재시도는 하지 않았습니다.

## 4. 측정 방법

주 비교 common은 기존과 같은 i-11..i+8 전체 지원입니다. 새 모델의 짧은 문맥을 반영하는 native i-4..i+3은 별도 지원 감도입니다. 모든 point-valid 참조는 FN에 남습니다. native 결과를 선택에 쓰거나 문맥 변경 이득을 순수 모델 이득으로 부르지 않습니다.

개발125에서 common 지원은17604/67277={pct(cov['masks']['common']['fraction'])}, ±3초 완화 관측 상한50.84%입니다. native 지원은44424/67277={pct(cov['masks']['native']['fraction'])}, 완화 상한96.03%입니다. 이는 실제 분류기 성능이 아닙니다. 선택된 모델이 없어 새 모델의 native/all125 품질 점수는 만들지 않았습니다.

## 5. 결과

| L2 | threshold | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 동시조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---|---|---|---|---|
{table}

F1만 높아진 후보도 사전 P/R 동시 조건을 통과하지 못했습니다. 실패를 보고 기준·분모·마스크·threshold 범위를 바꾸지 않았습니다.19파라미터 GPU 학습3회 합계 {sum(x['fit_s'] for x in train):.4f}초는 학습 kernel/optimizer 범위이며 입력준비·cache IO·평가·encoder startup을 포함한 end-to-end 속도가 아닙니다.

## 6. 무엇을 놓쳤나 (사례)

새 영상의 의미 사례를 직접 관찰하지 않았습니다. 통과 실패는 검증19의 정밀도·재현율 동시 조건에 대한 수치 관찰입니다. 신호 무반응이나 특정 조리 행동이 원인이라고 단정하지 않습니다. 가장 큰 F1 정책은 TP+27과 함께 FP+76이 늘어난 교환을 보였습니다.

## 7. 다음 단계에 주는 것 (제안)

이 회차의 결론은 제안 모델 보류·기존 Mobile 유지입니다. standalone 약점이 기존 후보와의 결합에서도 반복되는지는 별도 protocol/run으로만 확인합니다. 검증19를 재사용하면 개발 노출이 누적됨을 계속 표시하고 과거4를 최적화에 쓰지 않습니다.

## 8. 한계

AI 참조의 의미 정확도는 검증하지 않았습니다. broad collection 그룹이 독립 주방을 뜻하지 않습니다. 검증19에서15정책을 고른 결과이며 통계적 개선·일반화·출시수준을 주장할 수 없습니다. 학습 성공과 채택은 별개입니다.

## 9. 재현

```powershell
& 'C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe' experiments/boundary_detection/20261026_S15P31E109-200_ai100/short_linear.py --run short_linear_v1 --code-commit f690a22b0fd24c0eac466bc5fce0928fdf5bc5c8
python experiments/boundary_detection/20261026_S15P31E109-200_ai100/verify_short_linear.py
```

존재하는run은 덮어쓰지 않습니다. 검증도 별도 immutable 출력 폴더를 사용합니다.

| 항목 | 값 |
|---|---|
| 입력 해시 | 이전 feature manifest·allocation·125결과 SHA를 short_linear_freeze.json에 고정 |
| 설정 파일 | short_linear_freeze.json·short_linear_scope_addendum.json |
| 결과 위치 | runs/short_linear_v1·runs/short_linear_verification_v1 |
| 검증 | 직접 window375·mask250·train norm3·CPU재생375(maxerr4.18e-7)·Hungarian855행 PASS |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | 과거4 loaded 필드 의미 | 공통metadata파싱과모델코호트접근 구분 | 학습/선택/score 접근0·조건 변경0 |
| 2026-10-26 | 완료129와후속회차 분리 | 기존원결과보존 | source별도commit·새run·실패후fallback |
'''
(H/'short_linear_report.md').write_text(md,'utf-8');print('SHORT_LINEAR_REPORT_WRITTEN')
