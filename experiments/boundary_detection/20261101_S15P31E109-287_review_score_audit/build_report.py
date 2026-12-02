"""확정된 오프라인 결과로 공용 P 보고서 원고와 SVG를 만든다."""
import csv
import json
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
s=json.loads((HERE/'runs/offline_v2/summary.json').read_text())
rows=list(csv.DictReader((HERE/'runs/offline_v2/joined_reviews.csv').open(encoding='utf-8-sig')))
budgets=list(csv.DictReader((HERE/'runs/offline_v2/budget_retention.csv').open(encoding='utf-8-sig')))
report=HERE/'report';fig=report/'figures';fig.mkdir(parents=True,exist_ok=True)
# 공용 차트 스타일을 사용하고 내장 웹 글꼴과 같은 Pretendard로 측정한다.
from fontTools.ttLib import TTFont
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
sys.path.insert(0,str(REPO/'tools/reports'))
import benchmark_style
font=TTFont(REPO/'tools/reports/md_report/fonts/PretendardVariable.woff2');font.flavor=None
font_tmp=tempfile.TemporaryDirectory(prefix='ai100-font-')
font_path=Path(font_tmp.name)/'Pretendard.ttf';font.save(font_path)
font_manager.fontManager.addfont(str(font_path));benchmark_style.apply()
plt.rcParams.update({'font.family':font_manager.FontProperties(fname=str(font_path)).get_name(),'svg.fonttype':'none'})
f,ax=plt.subplots(figsize=(6.3,3.6))
for i,m in enumerate(s['methods']):
 lo,hi=m['auc_ci95'];ax.errorbar(m['auc'],i,xerr=[[m['auc']-lo],[hi-m['auc']]],fmt='o',color=benchmark_style.COLORS['baseline'],capsize=3)
 ax.text(.99,i,f"{m['auc']:.3f}",ha='right',va='center',fontsize=9)
ax.set_yticks(range(len(s['methods'])),[m['method'] for m in s['methods']]);ax.invert_yaxis();ax.set_xlim(0,1)
ax.axvline(.5,color=benchmark_style.COLORS['accent'],ls='--',lw=1)
ax.set_xlabel('의미 있는 경계 구분 AUC (0.5 = 무작위 순위 수준)');ax.grid(axis='y',visible=False)
benchmark_style.save(f,fig/'auc.svg');plt.close(f)
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 140"><title>검수 경계와 저장 점수 연결 흐름</title><desc>사람 답안과 AI 표본을 대조하고 원본과 시각으로 기존 점수를 연결한 뒤 표본 내 구분과 고정 예산을 분석한다.</desc>']
for i,(title,detail) in enumerate([('사람 검수 50개','AI가 선택한 경계 표본'),('식별·이력 확인','클립 · 시각 · 원본 · 해시'),('S1 저장 점수 연결','6개 방법 · 새 추론 없음'),('구분·예산 분석','48개 이진 답안 · 한계 기록')]):
 x=10+i*275
 svg.append(f'<g data-step="{i+1}" data-label="{title}"><rect x="{x}" y="20" width="250" height="90" rx="9" fill="white" stroke="#8050b9"/><text x="{x+125}" y="57" text-anchor="middle" font-family="Pretendard,sans-serif" font-size="19">{title}</text><text x="{x+125}" y="87" text-anchor="middle" font-family="Pretendard,sans-serif" font-size="15">{detail}</text></g>')
 if i<3:svg.append(f'<path class="flow-line" d="M{x+250} 65h25m-7 -5 7 5-7 5" fill="none" stroke="#8050b9"/>')
svg.append('</svg>');(fig/'flow.svg').write_text(''.join(svg))
method_table='\n'.join(f"| {m['method']} | {m['auc']:.3f} | {m['auc_ci95'][0]:.3f}–{m['auc_ci95'][1]:.3f} | {m['one_per_original_auc']:.3f} | {m['aligned_position_auc']:.3f} | 고정 점수 1회 · 원본 재표집 2,000회 |" for m in s['methods'])
budget_table='\n'.join(f"| {r['method']} | {r['reviewed_positive_kept']}/27 | {r['reviewed_negative_kept']}/21 | {r['selected_on_reviewed_clips']} |" for r in budgets if r['boundaries_per_valid_minute']=='8')
case_rows=[]
for meaningful in ('1','0'):
 r=next(r for r in rows if r['meaningful']==meaningful and r['repeat']=='반복 중 회차 전환')
 case_rows.append(f"| {r['clip_sha256'][:12]} | {r['boundary_s']}초 | 반복 회차 전환 | {r['meaning']} | 기타 | 반복이라는 관찰만으로 의미 여부를 결정할 수 없음 |")
body=f'''# AI100 사람 검수 경계에서 S1 점수는 의미 있는 전환을 구분하는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 에이전트 작성 · 2026-11-01 · 탐색 분석 완료, 제안(팀 결정 전) |
| Jira | S15P31E109-287 · 대표 Story S15P31E109-31 · Epic S1 |
| 질문 | 기존 S1 점수가 사람이 의미 있다고 판단한 경계를 더 높게 평가하는가? |
| 대상 | 24원본·27클립에서 AI가 선택한 50경계, 검수자 5명 |
| 정답 성격 | B 개인 사람 검수의 의미·위치 판단. 전체 시간축의 사람 정답은 아님. AI 참조는 D로 별도 유지 |
| 평가 층 | 후보 위치의 점수와 의미 판단 연결, 표본 내 후보 유지 여부 |
| 판독 주체 | 새 판독 없음. 기존 S1 저장 점수와 사람 답안 사용 |
| 매칭 · 허용 오차 | 후보 근접 유무 ±1초, 일대일 매칭 아님. 전체 경계 F1을 계산하지 않음 |
| 예산 | 지원 시간 분당 후보 4·8·12개 목표, 최소 간격 2초. 분당 판독 프레임으로 환산하지 않음 |
| 기준선 · 상한 | 구분 AUC 0.5, 같은 후보 수의 균일 간격. 상한·사람 간 일치도 미측정 |
| 개발 · 평가 분할 | 개발 노출된 고정 표본의 사후 분석. 기존 원본 단위 OOF 기록 사용, 새 학습·임계값 선택 없음 |
| 코드 · 자료 | analyze.py와 verify.py의 고정 해시 및 실행 당시 코드 상태는 runs/offline_v2/protocol.json. 기존 실행·라벨·검수 답안 해시 포함 |
| 모델 · 비용 | 새 모델 호출 0회, 토큰 0, GPU 실행 0, 다운로드 0. 과거 실행 비용은 재집계하지 않음 |

![분석 흐름](figures/flow.svg)

**그림 1.** 기존 검수와 저장 점수를 연결한 실제 분석 흐름이다. 새 영상 판독이나 학습은 하지 않았다.

## 요약

**쉽게 말하면:** S1 점수가 높다고 사람이 중요한 조리 전환으로 판단하는 것은 아니었다. 점수로 관측 위치를 고르면 균일 간격보다 의미 있는 검수 경계를 더 남기는 경우는 있었지만, 불필요한 경계도 함께 남았다. S1을 관측 위치 제안에 쓰고 의미 판단은 다음 단계에서 하는 구성이 적절한 후보이다.

- 의미 있음 27개, 의미 없음 21개, 애매 2개이다. 방법 6개 모두 50개 점수를 연결했고 이진 구분은 48개·23원본이다.
- 점수 구분 AUC는 0.513–0.608이며 원본 단위 95% 구간이 모두 0.5를 포함한다. 우수한 의미 판정기를 확인한 결과가 아니다.
- 원본당 첫 표본 1개만 쓰면 AUC가 0.523–0.777로 달라진다. 표본 가중 방식에 민감하므로 방법 순위를 확정하지 않는다.
- 반복 회차 24개 중 의미 있음 13개, 의미 없음 11개였다. 반복을 전부 병합하는 규칙을 만들 근거는 없다.
- 제안(팀 결정 전): S1 후보를 의미 판정으로 확정하지 않고, 균일 관측과 결합한 소규모 S2 판독 실험으로 연결한다.

## 1. 질문과 범위

AI100 전체를 다시 판독하기 전에, 이미 제출된 사람 검수와 기존 S1 신호의 관계를 확인한다. 193번의 과거 산출물은 수정하지 않고 287번의 별도 Run으로 보존한다. 모델 조합·재학습·영상 재생 검수·운영 설정 변경은 이번 범위가 아니다.

## 2. 정답 자료

답안 파일 5개에서 번호·클립 SHA·출처·경계 시각을 원래 표본과 대조했다. 50개 모두 complete이며 중복·누락이 없다. 원래 표본의 human_reviewed=false와 AI 출처는 그대로 보존했다. 사람 답안은 의미 판단의 근거로만 사용하며 전체 AI 라벨을 검수 완료로 승격하지 않았다.

의미 있음 27, 의미 없음 21, 애매 2이다. 위치 판단은 맞음 35, 1~3초 어긋남 9, 더 어긋남/경계 없음 6이다. 기존 동작 부류는 맞음 32, 틀림 18이다. 검수자는 서로 다른 표본을 맡았으므로 사람 간 일치도를 계산할 수 없다.

## 3. 방법과 비교 대상

S5_R0는 세부 손동작 AI 참조로 학습한 HGB와 움직임 결합, S5_R3는 R3 참조의 같은 계열 모델이다. change_R3는 저장된 U1_step_change 변화 신호이며 판독 모델이 아니다. CLIP_R4는 CLIP 특징 기반 경계 모델, TCN_R4는 시간 합성곱 모델, stack_R4는 상태 결합 모델이다. 이름의 R0/R3/R4는 과거 참조 규칙 버전이며 같은 학습 목표가 아니다.

원래 R4_core.json의 S5·픽셀 차분은 기록된 라벨 해시와 현재 파일이 달라 제외했다. expected는 509155954e4d52ba676317d4ccf26bc5d35c42d59657e21d435d29b7f17638ee, 현재는 b28efa75cfd87e5b72f4ba1637060b22e222a092e909deb9b85055148d0dea62이다. 이는 과거 실행 오류의 증명이 아니라 이 분석에서 이력을 충분히 확인하지 못했다는 뜻이다.

## 4. 측정 방법

점수 크기가 서로 달라 각 클립의 유효 후보 초 안에서 해당 경계 점수의 백분위를 계산한다. 현재 초와 직전 초 모두 라벨 지원이 있고 점수가 유한한 경우만 포함한다. 프로토콜 비준수 원본은 제외하며, 결측은 실패나 0점으로 바꾸지 않는다. 여섯 방법의 공통 지원 구간과 원본 식별을 검사했다.

AUC는 의미 있음 점수가 의미 없음보다 높은 비율이며 동점은 0.5로 처리한다. 원본 단위 복원 재표집 2,000회로 95% 범위를 계산했다. 모든 방법에 같은 seed 20261101을 적용한다. 별도 민감도는 원본당 번호가 가장 이른 1개와 위치가 맞다고 답한 33개 이진 표본이다. 이는 독립 확인 시험이 아니다.

후보 예산 비교는 클립별 유효 후보 초의 길이에 비례해 목표 개수를 올림하고 점수 상위에서 2초 간격으로 고른다. 균일 기준은 같은 개수를 지원 구간에 균등 배치한다. ±1초 근처에 후보가 남는지 관찰한다. 하나의 후보가 여러 검수 경계 근처에 있을 수 있어 이 값은 일대일 경계 재현율·정밀도가 아니다.

## 5. 결과

| 방법 | AUC | 원본 재표집 95% 범위 | 원본당 1개 AUC | 위치 맞음만 AUC | 반복 수 · 범위 |
|---|---:|---|---:|---:|---|
{method_table}

![의미 경계 구분과 불확실성](figures/auc.svg)

**그림 2.** 가로축은 구분 AUC, 점은 48개 표본의 결과, 선은 원본 단위 재표집 95% 범위다. 모든 범위가 무작위 순위 수준인 0.5와 겹친다. 각 방법은 고정 점수 1회이며 새 학습 반복 결과가 아니다.

**후보 분당 8개 목표에서의 검수 표본 유지**

| 방법 | 의미 있음 유지 | 의미 없음도 유지 | 검수 클립 전체 후보 수 |
|---|---:|---:|---:|
{budget_table}

모두 27클립의 유효 지원 시간 92.25분에서 749개 후보다. 클립별 올림 때문에 실제 비율은 분당 약 8.12개다. 이 후보 전체가 검수된 것은 아니므로 749개를 분모로 정밀도를 계산할 수 없다. 균일 기준은 의미 있음 11개, S5_R0는 19개를 남겼지만 의미 없음도 10개에서 13개로 늘었다. 이는 관측 위치 제안의 가능성이며 토큰 절감·최종 판독 개선 측정은 아니다.

## 6. 무엇을 놓쳤나 (사례)

| 영상 | 시각 | 사건 | 결과 | 원인 분류 | 설명 |
|---|---:|---|---|---|---|
{chr(10).join(case_rows)}

반복 회차라는 동일 관찰에 서로 다른 의미 판단이 존재한다. 이것을 사람 간 불일치로 부르지는 않는다. 서로 다른 사례를 다른 사람이 검수했기 때문이다. 영상 재판독 없이 인과 원인을 신호 무반응이나 판독 오류로 확정하지 않았다.

## 7. 다음 단계에 주는 것 (제안)

S1은 변화가 있는 곳의 관측 후보를 제안하고, S3에서 재료·동작·상태를 판독한 뒤 S4에서 목적에 맞는 단계로 구성한다. 세부 반복 동작은 원자료에 보존한다. 높은 점수 하나로 의미 있는 경계를 확정하거나 반복 회차를 일괄 병합하지 않는다.

다음 실험은 같은 최종 프레임 예산의 균일 관측 대 균일+S1 관측을 비교한다. 우선 기존 검수 원본과 겹치지 않는 개발 영상에서 계획을 고정하고, 의미 있는 전환의 보존·판독 비용·사람 수정 시간을 측정한다. 현재 50개는 오류 분석에 사용했으므로 새로운 독립 시험처럼 재사용하지 않는다. 누락률을 알아보려면 AI가 경계를 제안하지 않은 구간도 검수해야 한다.

## 8. 한계

AI가 선택한 경계만 뽑은 표본이다. 미검출 사건과 전체 시간축 정밀도·재현율·최종 라벨 품질은 알 수 없다. 원본별 반복 표본과 검수자 배정의 영향이 섞이며 원본당 1개 민감도가 크다. AUC 순위만으로 모델 교체를 결정할 수 없다.

기존 OOF는 원본 단위로 기록돼 있지만 이 분석에서 모델을 다시 학습해 누출 여부를 독립 재검증하지 않았다. 위치가 어긋난 답안도 주 분석에는 포함하고 위치 맞음 민감도를 별도 보고했다. 해시가 다른 실행은 제외했으며 새 특징·가중치 추출도 없다.

## 9. 재현

```sh
python experiments/boundary_detection/20261101_S15P31E109-287_review_score_audit/verify.py
node tools/reports/md_report/check.js experiments/boundary_detection/20261101_S15P31E109-287_review_score_audit/report/body.md --strict
```

analyze.py는 원래 입력에서 offline_v2를 생성하며 기존 Run이 있으면 덮어쓰지 않고 중단한다. 재현 실행은 별도 체크아웃에서 보존 결과 폴더를 제외하고 실행한다. verify.py는 보존 결과를 바꾸지 않고 입력 해시와 계산을 확인하고 verification.json을 기록한다. NumPy·SciPy·scikit-learn과 그림 생성용 matplotlib·fontTools·brotli가 필요하다.

- 입력별 SHA-256, 코드 해시, 기반 커밋, 실행 시 수정 경로: runs/offline_v2/protocol.json
- 검증: 검수 결합 방어 검사 2개, SciPy 백분위 300개, scikit-learn AUC 6개 대조 통과
- 전체 행별 연결: runs/offline_v2/joined_reviews.csv
- 분당 4·8·12개 결과: runs/offline_v2/budget_retention.csv
- 데스크톱 1280px·모바일 390px에서 가로 넘침과 브라우저 오류가 없고 Pretendard 적용을 확인했다(render_check.json).
- 공통 실험 인덱스 검사는 기존 context_rules_pilot의 ai100_provenance 누락 참조로 실패한다. 기반 커밋에도 같은 누락이 있음을 확인했고 원래 행은 바꾸지 않았다. 새 행의 경로·의존성은 별도로 통과했다(index_check.json).
- 처음 계산한 버전은 offline_v1에 코드 스냅샷과 함께 보존했다. v2에서 균일 기준과 위치 맞음 민감도를 추가했으며 기존 AUC 값은 동일하다.

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-11-01 | 최초 분석과 v2 보완 | 원본 단위 연결·검수·해시와 균일 기준 확인 | 기존 운영 설정·AI 라벨·검수 상태 변경 없음 |

## 용어 설명

- AUC: 의미 있다고 답한 경계를 의미 없다고 답한 경계보다 높게 순위 매기는 정도다. 0.5는 무작위 순위 수준이다.
- OOF: 해당 원본을 학습에서 제외한 fold에서 예측했다고 기록된 값이다. 독립 최종 시험을 뜻하지 않는다.
- 백분위: 같은 클립의 유효 시점 점수 중에서 해당 점수가 어느 정도 높은지 나타낸다.
- HGB: 특징과 움직임을 입력받는 트리 기반 경계 모델이다. TCN은 시간 순서의 특징을 읽는 합성곱 모델이다.
- 재표집: 원본 영상 묶음을 다시 뽑아 표본 변화에 따른 범위를 추정하는 계산이다.
'''
(report/'body.md').write_text(body)
print(report/'body.md')
