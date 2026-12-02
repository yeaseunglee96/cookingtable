"""RunPod 기존 증거를 읽어 팀 P 양식 원고·그림을 생성한다. 모델 실행 없음."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
REPO=next(p for p in HERE.parents if (p/'tools/reports/benchmark_style.py').exists())
SOURCE_COMMIT='b617bc0306'
URL=f'https://lab.ssafy.com/s15-final/S15P31E109/-/blob/{SOURCE_COMMIT}/'
def read(p):return json.loads((BASE/p).read_text())
def link(p):return URL+str((BASE/p).relative_to(REPO))
score=read('day9_lora/runs/pod/eval/score_lora.json')
groups=read('day10_s4/group_results.json')
train=read('day9_lora/runs/pod/train/train_report.json')
serving=read('day9_lora/runs/pod/eval/summary.json')
quant=read('day9_quant/runs/pod/score_quant.json')
fig=HERE/'figures';fig.mkdir(exist_ok=True)
inputs=[BASE/p for p in ['README.md','model_revisions.json','day2_probe/README.md','day3_serving/README.md','day4_e2e/README.md','day8_gates/README.md','day8_gates/t4/split_lock.json','day9_lora/README.md','day9_lora/preregistration.md','day9_lora/runs/pod/eval/score_lora.json','day9_lora/runs/pod/train/train_report.json','day9_lora/runs/pod/eval/summary.json','day9_quant/README.md','day9_quant/preregistration.md','day9_quant/runs/pod/score_quant.json','day10_s4/README.md','day10_s4/preregistration.md','day10_s4/group_results.json']]
manifest={'source_commit':subprocess.check_output(['git','rev-parse',SOURCE_COMMIT],cwd=REPO,text=True).strip(),
          'report_date':'2026-11-06','kind':'existing_result_synthesis_not_new_experiment',
          'sources':{str(p.relative_to(REPO)):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}
for p in inputs:
 raw=subprocess.check_output(['git','show',SOURCE_COMMIT+':'+str(p.relative_to(REPO))],cwd=REPO)
 assert raw==p.read_bytes(),str(p)
(HERE/'source_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
from fontTools.ttLib import TTFont
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
sys.path.insert(0,str(REPO/'tools/reports'))
import benchmark_style as style
with tempfile.TemporaryDirectory(prefix='runpod-report-font-') as tmp:
 font=TTFont(REPO/'tools/reports/md_report/fonts/PretendardVariable.woff2');font.flavor=None
 fp=Path(tmp)/'Pretendard.ttf';font.save(fp);font_manager.fontManager.addfont(str(fp));style.apply()
 plt.rcParams.update({'font.family':font_manager.FontProperties(fname=str(fp)).get_name(),'svg.fonttype':'none','svg.hashsalt':'runpod-synthesis-20261106'})
 f,ax=plt.subplots(figsize=(3.4,2.8))
 for i,c in enumerate(['dev','final']):
  a,b=score[c]['base'],score[c]['ckpt_ep2']
  ax.bar(i-.17,a['f1'],width=.3,color=style.COLORS['baseline'],label='학습 전 2B' if i==0 else None)
  ax.bar(i+.17,b['f1'],width=.3,color=style.COLORS['primary'],label='LoRA 2B' if i==0 else None)
  for offset,value in [(-.17,a['f1']),(.17,b['f1'])]:ax.text(i+offset,value+.02,f'{value:.3f}',ha='center',fontsize=8)
 ax.set_xticks([0,1],['개발 67클립','최종 확인 18클립']);ax.set_ylabel('자세한 행동 경계 F1 (±2초)');ax.set_ylim(0,1);ax.legend(loc='upper left',ncol=2,fontsize=7);ax.grid(axis='x',visible=False);style.save(f,fig/'lora_f1.svg');plt.close(f)
 f,ax=plt.subplots(figsize=(3.4,2.8))
 names=['기존 경로','기본 2B+Luna','LoRA 2B+Luna','LoRA 2B+2B']
 vals=[.443,groups['luna:2b_base9']['tol5']['f1'],groups['luna:2b_lora']['tol5']['f1'],groups['server:2b_lora']['tol5']['f1']]
 ax.barh(range(4),vals,color=[style.COLORS['baseline'],style.COLORS['baseline'],style.COLORS['primary'],style.COLORS['accent']]);ax.set_yticks(range(4),names);ax.invert_yaxis();ax.set_xlim(0,.58);ax.set_xlabel('레시피 단계 경계 F1 (±5초)');ax.grid(axis='y',visible=False)
 for i,v in enumerate(vals):ax.text(v+.008,i,f'{v:.3f}',va='center',fontsize=8)
 style.save(f,fig/'s4_f1.svg');plt.close(f)
# 공용 SVG 계약을 따른 실제 흐름 도식. 인쇄본에는 움직임이 없다.
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 560"><title>판독 개선과 S4 묶기의 서로 다른 결과</title><desc>같은 영상의 학습 전과 LoRA 판독을 비교한 뒤 의미 묶기에서 남은 병목을 확인한다. 참조는 Luna AI이며 사람 정답이 아니다.</desc>']
for i,(title,detail) in enumerate([('고정 영상·AI 참조','학습 36 · 개발 67 · 확인 18'),('Qwen 2B 판독 증류','자세한 경계 F1 개선'),('S4 레시피 단계 묶기','기존 경로 수준에는 미달'),('후속 검증','사람 대조 · 상태 · 묶기 개선')]):
 x=10+275*i
 svg.append(f'<g data-step="{i+1}" data-label="{title}"><rect x="{x}" y="25" width="250" height="100" rx="9" fill="white" stroke="#8050b9"/><text x="{x+125}" y="66" text-anchor="middle" font-size="19" font-family="Pretendard,sans-serif">{title}</text><text x="{x+125}" y="99" text-anchor="middle" font-size="15" font-family="Pretendard,sans-serif">{detail}</text></g>')
 if i<3:svg.append(f'<path class="flow-line" d="M{x+250} 75h25m-7 -5 7 5-7 5" fill="none" stroke="#8050b9"/>')
svg.append('<rect x="10" y="165" width="1075" height="365" rx="10" fill="#f6f3fa"/>')
for y,heading,detail in [
 (225,'판독 경계 F1  0.482 → 0.700','최종 확인 18클립 모두 개선 · Luna AI 참조 기준'),
 (335,'S4 단계 F1  0.375 < 기존 0.443','±5초 · 개발 10클립 · 판독 개선 이후에도 묶기 과제는 남음'),
 (445,'다음 판단: 사람 대조와 S4 보완','운영 교체 전 검증 필요 · 이번 보고서의 추가 GPU 실행 없음')]:
 svg.append(f'<text x="45" y="{y}" font-size="29" font-weight="600" font-family="Pretendard,sans-serif">{heading}</text><text x="45" y="{y+39}" font-size="23" font-family="Pretendard,sans-serif">{detail}</text>')
svg.append('</svg>');(fig/'flow.svg').write_text(''.join(svg))
lora_rows=[]
for c,label in [('dev','개발 67클립'),('final','최종 확인 18클립')]:
 for k,name in [('base','학습 전'),('ckpt_ep2','LoRA 2바퀴')]:
  m=score[c][k];tp=m['ref']-m['missed'];assert abs(2*tp/(m['pred']+m['ref'])-m['f1'])<.00011
  lora_rows.append(f"| {label}·{name} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['failed_calls']}/{m['calls']} |")
final=score['final'];gains=[final['ckpt_ep2']['per_clip_f1'][k]-v for k,v in final['base']['per_clip_f1'].items()]
s4_rows=[]
for k,label in [('luna:2b_base9','기본 2B 판독+Luna'),('luna:2b_lora','LoRA 2B 판독+Luna'),('server:2b_base9','기본 2B 판독+기본 2B'),('server:2b_lora','LoRA 2B 판독+기본 2B')]:
 m=groups[k];s4_rows.append(f"| {label} | {m['tol2']['f1']:.3f} | {m['tol5']['f1']:.3f} | {m['calls']} |")
quant_rows=[]
for k,label in [('2b_bf16','2B BF16'),('2b_fp8','2B FP8'),('27b_bf16','27B BF16'),('27b_int4','27B GPTQ Int4')]:
 a,b=quant[k]['r1'],quant[k]['r2'];quant_rows.append(f"| {label} | {a['f1']:.3f} / {b['f1']:.3f} | {(a['failed_rows']+b['failed_rows'])*50:.2f}% | {(a['not_visible_rows']+b['not_visible_rows'])*50:.1f}% | 판독 2회 |")
body=f'''# 작은 영상 모델은 판독 비용을 줄이면서 경계와 레시피 품질을 유지하는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 에이전트 작성 · 2026-11-06 · 기존 결과 종합 분석 완료, 제안(팀 결정 전) |
| Jira | S15P31E109-494 중심 · 관련 435·474·479·483 · 대표 Story S15P31E109-39, Epic S3 |
| 질문 | RunPod 소형 VLM의 실행 최적화와 증류가 판독 품질·비용·S4 레시피 단계까지 이어지는가? |
| 대상 | AI100 기반. LoRA 개발 67클립·최종 확인 18클립, S4 개발 10클립, 양자화 13클립. 서로 다른 시험을 합산하지 않음 |
| 정답 성격 | D 기계·AI 참조, assistant_or_model_draft_not_human_gt. Luna 행동 라벨·404 레시피 단계 참조. 사람 검수 정답 아님 |
| 평가 층 | S3 판독에서 유도한 자세한 행동 경계와 S4 레시피 단계 경계를 분리 |
| 판독 주체 | Qwen3.5-0.8B·2B·27B와 2B LoRA. Luna는 기존 실행기의 요청 이름이며 실제 런타임 식별은 원기록 범위에 따름 |
| 매칭 · 허용 오차 | 시각 경계 일대일 매칭. 자세한 경계 주 지표 ±2초, S4 ±2·5초. 사진·문장 일치와 구분 |
| 예산 | 소형 판독: 3초 간격, 448px 사진 8장/창, 24초/창. 분당 약 20장. 끝 창·겹침 변형은 각 원기록 따름 |
| 기준선 · 상한 | 같은 실행의 학습 전 2B, 기존 EG2+KTS+Luna 경로, 같은 개수 무작위 경계. 사람 기준 상한 미측정 |
| 개발 · 평가 분할 | LoRA: 원본·기록된 근접 중복 그룹을 묶어 분리, 개발에서 체크포인트 선택. S4는 개발10만, 양자화는 노출된 개발 자료 |
| 코드 · 자료 | 원격 exp/S15P31E109-435-vlm-diag, 기준 커밋 b617bc0306. source_manifest.json에 기존 원자료 18개 해시 고정 |
| 모델 · 비용 | 이번 보고서의 새 모델 호출·GPU 실행 0회. 원래 Pod 시간×단가 추정과 처리 비용을 구분, 실제 청구 원장 미조회 |

![판독과 레시피 단계의 서로 다른 결과](figures/flow.svg)

**그림 1.** 실제 수행한 시험을 역할별로 정리했다. 판독 경계 개선이 곧 레시피 완성을 뜻하지 않는다. 이 PDF는 팀 P 양식의 정적 인쇄본이다.

## 요약

**쉽게 말하면:** 작은 2B 모델도 Luna 라벨로 학습하자 자세한 행동 전환을 훨씬 잘 따라갔다. 하지만 그 출력을 레시피 단계로 묶는 단계에서는 기존 경로에 못 미쳤다. 현재 성과는 저비용 판독기의 가능성 확인이며, 사람에게 유용한 레시피를 안정적으로 만드는 문제는 남아 있다.

- **2B 증류는 유망하다.** 개발 F1은 0.468→0.683, 최종 확인은 0.482→0.700이다. 최종 확인 18클립 모두 올랐고 정밀도도 함께 상승했다.
- **서빙 최적화 효과가 컸다.** HF 대비 vLLM 단일 창은 약 3.2배, 32창 묶음의 처리량은 HF 단일 처리 대비 약 48배였다. 이는 같은 동시성의 순수 모델 속도 비교가 아니다.
- **S4는 여전히 병목이다.** LoRA 판독+Luna 묶기는 ±5초 F1 0.375로 학습 전 0.293보다 높지만 기존 경로 0.443에는 못 미친다. 기본 2B 서버 묶기는 10편 중 6편에서 형식 실패했다.
- **상태 정보가 빠졌다.** 교사 목표에 state가 없어 LoRA 출력의 상태 설명이 약 97%에서 0%가 됐다. 판독의 경계 점수와 후속 단계가 요구하는 정보가 다르다.
- **제안(팀 결정 전):** 사람 확인 카드 대조 → 상태 필드의 필요성 결정 → 손실 없는 S4 입력 압축 → 필요 시 S4 별도 증류 → 전체 경로 재평가 순으로 진행한다.

## 1. 질문과 범위

우리 목표는 영상을 촘촘하게 판독하는 비용을 줄이면서 필요한 조리 사건을 보존하는 것이다. 이번 문서는 11월 5~6일 소형 VLM 실행, 양자화, LoRA, S4 시험을 종합한다. 폴더의 day2~day10은 시험 단계 번호이며 열흘 연속 실행했다는 뜻이 아니다.

다룬 범위는 저장된 실행·학습·채점 기록의 비교와 해석이다. 새 GPU 실행, 모델 재학습, 운영 교체, 원본 라벨 수정은 하지 않았다. FLORA 사람 검수 16편 시험(387)은 별도이며, 현재 저장소 기록은 GPU 실행 전이다. 이번 증류의 교사는 FLORA가 아닌 Luna다.

원격 결과는 exp/S15P31E109-435-vlm-diag의 b617bc0306에 고정했다. 이전 세션의 AI100 검수 50개는 이번 LoRA 시험의 사람 정답으로 사용되지 않았다.

## 2. 정답 자료

| 시험 | 자료 | 길이·참조 | 해석 |
|---|---|---|---|
| LoRA 학습 | 36클립 | 약 478분, Luna 목표 | 학습용 |
| LoRA 개발 평가 | 67클립 | 약 392분, 3,132경계 | 체크포인트 선택, 일부 과거 노출 |
| LoRA 최종 확인 | 18클립 | 약 293분, 2,339경계 | 이번 학습의 선택에는 미사용 |
| S4 비교 | 개발 10클립 | 151.2분, 레시피 단계 170경계 | 개발 분석, 최종 시험 아님 |
| 양자화 비교 | 13클립·12그룹 | 147.8분, 1,181경계 | 창 실험 미사용 개발 표본 |

AI100 129클립을 원본 키와 근접 중복 9쌍으로 묶은 92그룹에서 train 36·dev 75·final 18로 잠갔다. dev 75 중 F5 참조가 있는 67클립만 평가했다. 기록된 클립 집합이 겹치지 않고 근접 중복 9쌍이 같은 분할에 남는 것을 이번에 대조했다. 알려지지 않은 중복까지 없음을 증명한 것은 아니다.

교사와 평가 참조가 모두 Luna여서 같은 어휘·경계 밀도를 따르는 효과가 섞인다. final은 이 학습에서 처음 채점했지만 앞선 day3 검증 풀 기반으로 정했으므로 프로젝트 전체에서 완전 미노출인 새 외부 시험으로 표현하지 않는다. 기존 사람 검수 Dataset 16편과 원본·시간이 겹치는 자료는 없어 사람 대조는 미실행이다.

## 3. 방법과 비교 대상

| 방법 | 역할 | 고정·변경 사항 |
|---|---|---|
| Qwen3.5-2B BF16 | 판독 비교 기준 | 같은 실행에서 다시 판독 |
| 2B BF16+LoRA | 판독 개선 후보 | r16, α32, 2바퀴, dev에서 선택 |
| 기존 EG2+KTS+Luna | 전체 경로 비교 기준 | 원보고서의 동일 개발10 결과 |
| 기본 2B·27B 서버 묶기 | S4 대안 | 판독 로그를 레시피 단계로 묶음 |
| 2B FP8·27B GPTQ Int4 | 양자화 후보 | 같은 카드·입력, 체크포인트 제작 방식은 다름 |
| 같은 개수 무작위 경계 | 밀도 기준선 | 사후 보조 분석, 교사 품질 상한 아님 |

2B 기반 revision은 15852e8c, 27B BF16은 fc05daec, 27B GPTQ Int4는 8f0c09f2다. LoRA는 언어 모델의 96개 모듈 약 1,091만 매개변수를 학습했다. 새 모델 전체를 처음부터 학습한 것은 아니다.

학습 창은 {train['windows']:,}개, 2바퀴, 최적화 294걸음이다. 보류 사진의 손실 토큰 8,871개를 제외했으며 위치 탐색 대체는 0개다. 학습은 {train['train_min']:.1f}분, 최대 메모리는 약 {train['peak_mem_gb']:.1f}GB였다. 첫 4090 실행의 OOM 뒤 기울기 체크포인팅을 추가했고 PRO 6000에서 완료했다.

## 4. 측정 방법

자세한 경계는 판독의 동사·대상 변화에서 만들고, Luna F5 1초 참조의 by_d 8 경계에 ±2초 일대일로 대응한다. S4는 묶인 레시피 단계의 시작을 404 참조에 ±2·5초로 대응한다. 두 층의 F1은 서로 다른 문제이므로 직접 대소 비교하지 않는다.

LoRA는 같은 vLLM 엔진에서 base와 체크포인트를 같은 지시문·입력·파서로 읽었다. dev F1으로 2바퀴를 골랐고 선택하지 않은 1바퀴의 final 출력은 생성됐지만 채점하지 않았다. 채택 후보 기준은 F1 +0.05 이상, precision 하락 0.02 이내, 실패·빈 프레임 증가 0.001 이내다. 학습 seed 1개·학습 1회 결과다.

양자화 시험은 두 번 반복하고 원본 그룹 부트스트랩 5,000회로 짝 차이의 95% 범위를 구했다. 실패·빈 라벨을 앞 라벨로 이월하는 민감도와 엄격 규칙의 주 판정을 혼합하지 않는다. 과거 day4의 이월 규칙 결과는 LoRA 엄격 비교와 완전 동일 조건이 아니다.

시간은 입력 처리, 모델 적재, 판독·묶기, 콜드 스타트를 구분한다. 32창 처리량을 단일 창 지연으로 바꾸지 않는다. 이미 준비된 프레임의 추론 시간에는 원본 다운로드·디코드·업로드가 빠져 있다. 서로 다른 GPU 카드의 시간을 그대로 서비스 수치로 이전하지 않는다.

## 5. 결과

### 5.1 자세한 경계: LoRA 개선은 확인됐다

| 자료·조건 | 정밀도 | 재현율 | F1 ±2초 | 실패 호출 |
|---|---:|---:|---:|---:|
{chr(10).join(lora_rows)}

![LoRA 전후 자세한 행동 경계 F1](figures/lora_f1.svg)

**그림 2.** 같은 실행 안에서 base와 선택된 LoRA를 비교했다. 개발 +0.215, 최종 확인 +0.218이다. 학습 1회·seed 1개이며, 이 막대에 학습 반복 불확실성 구간을 붙일 자료는 없다.

최종 확인은 {sum(v>0 for v in gains)}/18클립이 개선됐다. 클립별 F1 차이는 +{min(gains):.3f}~+{max(gains):.3f}다. dev는 47개 개선·13개 동률·7개 하락이다. 짧은 클립의 ±1.0 차이도 있으므로 micro 집계만으로 모든 영상이 나아졌다고 하지 않는다.

최종 precision은 0.609→0.658, recall은 0.399→0.748이다. 예측 밀도는 분당 5.24→9.09개가 됐다. 같은 개수 무작위 F1 0.478보다 LoRA 0.700이 높아, 경계 수 증가만으로 설명되지는 않는다. 다만 어휘 정규화·형식 안정·교사 밀도 학습의 몫은 분리 측정하지 않았다.

### 5.2 S4: 판독 개선이 레시피 단계 개선을 보장하지 않는다

| 판독+묶기 경로 | F1 ±2초 | F1 ±5초 | 묶기 호출 |
|---|---:|---:|---:|
{chr(10).join(s4_rows)}

기존 EG2+KTS+Luna 경로는 0.299·0.443이다. LoRA+Luna는 같은 base+Luna보다 ±5초에서 +0.082이지만 기존 경로에는 −0.068이다. S4는 개발10만 측정했으며 final 평가는 없다.

![S4 레시피 단계의 남은 격차](figures/s4_f1.svg)

**그림 3.** 같은 개발10의 S4 ±5초 결과다. 기존 경로는 day4 저장 결과이고, 나머지는 day10 짝 비교다. 판독 로그·실패 이월 조건이 완전히 같지 않아 모델 순위 확정용 단일 대회로 해석하지 않는다.

서버 묶기는 판독용 LoRA가 붙지 않은 기본 2B였다. LoRA 판독 로그는 1,243줄로 base의 729줄보다 1.7배 길었고 state 설명이 없다. 기본 2B는 단계로 요약하지 못하고 로그를 옮겨 적다가 4,096토큰 상한에 걸려 10편 중 6편에서 JSON 실패했다. 이 실패는 판독 증류 무효가 아니라 S4 모델·입력 계약을 별도로 개선해야 한다는 근거다.

### 5.3 서빙: 생성 오버헤드와 시작 시간을 나눠 봐야 한다

| 조건 | 측정값 | 해석 |
|---|---|---|
| 2B HF 배치1 → vLLM 배치1 | 창당 4.05초 → 1.26~1.30초 | 약 3.2배, 품질 미측정 단계 |
| vLLM 32창 동시 | 전체 약 2.7초, 창당 환산 0.084초 | HF 단일 처리 대비 처리량 약 48배 |
| 4090 FP8 동시64 | 64창 6.13초, 분당 624창 | 형식 성공과 처리량이지 판독 정확도 아님 |
| 4090 시작 | 첫 120.7초, 캐시 있을 때 39.9초 | 저빈도 서비스에서 중요한 비용·지연 |
| LoRA 개발67 일괄 판독 | base 54.77초, LoRA 46.81초 | PRO 6000, 첫 시도 합계, 적재 169.6초 제외 |

원래 HF 시험에서 입력 전처리는 창당 약 0.03초, 입력 처리는 0.03~0.06초였고 98% 이상이 출력 생성이었다. 이는 당시 코드·기기·입력에서의 병목 측정이며 모든 VLM의 일반 비율은 아니다.

전체 경로의 원보고서 정규화 값은 10분 영상당 기존 경로 약 121초, base 2B 서버 경로 약 8.9초였다. 빠른 경로의 S4 F1은 낮았다. LoRA+Luna 약 20초는 과거 2B 판독 시간과 이번 Luna 호출 시간 합계의 정규화를 결합한 참고치다. LoRA 영상 한 편의 실제 종단 지연을 직접 측정한 값이 아니다. 병렬 호출 시간의 합계와 사용자 체감 응답 시간도 구분한다.

### 5.4 양자화: 가장 빠른 설정과 품질을 지킨 설정은 다르다

| 조건 | F1 r1 / r2 | 형식 실패 행 평균 | not_visible 평균 | 반복 수 · 범위 |
|---|---:|---:|---:|---|
{chr(10).join(quant_rows)}

2B FP8−BF16의 F1 차이는 −0.018, 95% 범위 −0.033~−0.001로 등록된 비열등 기준을 통과하지 못했다. 형식 실패가 줄어도 경계 품질 보존을 뜻하지 않았다. 27B Int4−BF16은 +0.060, +0.046~+0.077이지만 제작 방식·체크포인트가 달라 4비트 자체가 품질을 높였다고 단정할 수 없다.

27B Int4−2B BF16은 +0.024, −0.0003~+0.049로 우위를 확정하기 어렵다. 27B의 not_visible 약 20%가 실제 가림인지 별도 감사가 필요하다. LoRA의 성과는 BF16 기준이며 LoRA+FP8 품질을 측정한 결과는 없다. 이 양자화 표와 LoRA final 표는 자료가 달라 직접 순위를 매기지 않는다.

### 5.5 비용: 계산 비용과 실제 지출은 분리한다

| 기록 범위 | 추정 비용 | 포함·제외 |
|---|---:|---|
| LoRA 성공 Pod 약 32분 | 약 1.33달러 | 설치·적재·학습·평가, PRO 6000 단가 기준 |
| 첫 OOM 실패 실행 | 약 0.09달러 | 성공 실행 비용과 별도 |
| S4 서버 시험 약 10분 | 약 0.41달러 | Luna 개인 요금제 호출 비용은 별도 금액 미측정 |
| 4090 FP8 판독 환산 | 영상 1시간당 약 0.0036달러 | Pod 정상 처리만, 시작·유휴·저장·전송 제외 |

위 값은 전체 연구 비용 합계가 아니며 실제 청구 원장은 확인하지 않았다. 서버리스 환산 약 0.0054달러/영상 시간도 정상 처리 가정의 값이다. 종료·삭제 확인은 원보고서 당시의 기록이며 현재 Pod·볼륨 상태를 이번에 조회하지 않았다.

## 6. 무엇을 놓쳤나 (사례)

| 관찰된 문제 | 결과 | 원인 분류 | 증거와 한계 |
|---|---|---|---|
| LoRA state 필드 0% | 후속 묶기의 상태 설명 부족 | 기타 | 교사 목표에 state가 없었다. 일반 영상 이해 능력의 소실을 측정한 것은 아님 |
| LoRA 로그를 기본 2B로 묶음 | 10편 중 6편 JSON 실패 | 구간화 | 긴 로그·출력 상한·묶기 미학습의 복합 문제 |
| 기본 2B의 창 고정 | 라벨 변화가 창 시작에 집중 | 판독 오류 | day4에서 변화의 42%가 창 첫 프레임. LoRA 뒤 같은 지표는 별도 확인 필요 |
| 27B not_visible 다수 | 엄격 규칙에서 경계 판단 불가 | 기타 | 실제 가림 여부의 사람 감사 없음 |
| 0.8B 형식 실패 | 첫날 41.6%, 재시도 회복 0 | 기타 | 현재 코드·입력의 결과이며 0.8B 모델 전체의 한계로 일반화하지 않음 |

이번 보고서에서는 원본 영상을 새로 재생하지 않았다. 특정 재료 투입을 실제로 놓쳤다고 추가 판정하거나 원인별 전체 비율을 만들지 않았다. 실패를 숨기거나 유리한 채점 규칙으로 바꾸지 않았다.

## 7. 다음 단계에 주는 것 (제안)

**첫째, 사람 기준을 만든다.** 준비된 확인 카드에서 base와 LoRA 출력을 가능하면 이름을 가리고 비교한다. 짧은 재료 투입·반복 동작·가림·대기를 나눠 사건 보존과 수정량을 기록한다. Luna 참조 F1만으로 서비스 품질을 확정하지 않는다.

**둘째, 출력 계약을 맞춘다.** S3에서 동사·대상·상태·가시성의 의미와 미확정 값을 정한다. 필요한 state는 교사 자료를 보강한 뒤 학습하며, none과 not_visible을 같은 뜻으로 취급해도 되는지 확인한다. 이는 현 결과에서 정한 운영 변경이 아니라 후속 설계 제안이다.

**셋째, S4 입력은 손실 없이 줄인다.** 반복된 표현·중복 설명을 구조화하고 시간·사건 ID를 유지한다. 짧은 손동작이나 none을 일괄 병합하면 투입 사건을 지울 수 있으므로 원시 기록을 보존하고 압축 전후 사건 보존을 검증한다.

**넷째, S4도 별도 학습한다.** 판독용 LoRA와 묶기용 학습 목표는 다르다. Luna 레시피 단계 교사를 사용할 경우 사람 대조와 개발·확인 분할을 따로 정하고, 동일 자료·같은 파서·같은 출력 예산으로 비교한다.

**다섯째, 전체 비용을 다시 잰다.** 디코드·프레임 선택·전송·적재·추론·묶기·실패 재시도·유휴를 포함한다. LoRA+FP8·4090 서비스 지연은 별도 시험하며, 지금 측정한 정상 처리량으로 대신하지 않는다.

## 8. 한계

모든 주요 품질 참조가 Luna AI다. 학습 교사·판독 비교·레시피 참조가 겹쳐 같은 표현을 재현한 효과가 섞인다. 사람이 보기에 올바른 재료·동작·레시피인지와는 다른 지표다.

학습은 1회·seed 1개, final은 18클립이다. dev는 반복 노출됐고 final은 앞선 검증 풀에서 구성했다. S4는 개발10뿐이며 모델 전체의 일반화나 최종 서비스 품질을 대표하지 않는다. 지시문·형식 처리·파서·관측 간격·자료가 다른 시험 사이의 숫자는 참고 비교로 제한한다.

과거 27B 비교에서는 형식 실패·가시성 처리의 영향이 크다. 양자화의 속도와 의미 품질을 분리해야 한다. 동일 조건의 LoRA 학습 반복, 사람 대조, 최종 S4 평가와 실제 서비스 부하는 미측정이다.

선택된 어댑터는 원보고서상 RunPod 볼륨의 ckpt_ep2에 있으며 Git에는 약 43MB 어댑터를 넣지 않았다. 현재 가중치 실재·접근 가능 여부는 이번에 확인하지 않았다. 코드와 숫자를 재현하는 것과 GPU에서 같은 모델을 다시 서비스하는 준비는 다르다.

## 9. 재현

이 문서는 기존 실행을 다시 돌리지 않고 고정된 결과에서 생성한다. 원자료의 기준 커밋과 SHA-256은 source_manifest.json, 이번 숫자 대조는 verification.json에 남긴다. PDF는 내장 Pretendard와 공용 P 렌더러의 인쇄 규칙을 사용하며 A4로 출력한다.

```sh
node tools/reports/md_report/check.js report.md --strict
node tools/reports/md_report/build.js report.md --html --static
```

실제 명령은 이 폴더에서 실행할 때 저장소의 tools 경로를 지정한다. 동봉한 export_pdf.py가 내용 검사·정적 HTML 생성·PDF 출력·페이지 검사까지 실행한다. 그림 재생성은 build_report.py와 NumPy·matplotlib·fontTools·brotli가 필요하다. GPU·외부 모델은 필요 없다.

### 고정 근거 색인

- [S01 증류 실행·판정]({link('day9_lora/README.md')}) · [학습 사전 등록]({link('day9_lora/preregistration.md')})
- [S02 S4 결과]({link('day10_s4/README.md')}) · [S4 사전 등록]({link('day10_s4/preregistration.md')})
- [S03 vLLM 병목 측정]({link('day2_probe/README.md')}) · [서빙 카드·시작 시간]({link('day3_serving/README.md')})
- [S04 전체 경로 비교·측정 한계]({link('day4_e2e/README.md')})
- [S05 양자화 짝 비교]({link('day9_quant/README.md')}) · [양자화 사전 등록]({link('day9_quant/preregistration.md')})
- [S06 교사·자료 분할 관문]({link('day8_gates/README.md')})

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-11-06 | 최초 종합·PDF 작성 | 기존 결과를 팀 양식으로 통합하고 측정 층을 구분 | 새 실험·운영 변경 없음 |
| 2026-11-06 | LoRA Pod 비용 표기 | 원보고서의 timings.tsv 정정 반영 | 과거 42분·1.73달러 대신 약 32분·1.33달러 사용 |

## 용어 설명

- VLM: 사진·영상과 문장을 함께 처리하는 모델이다. BF16·FP8·Int4는 계산·가중치 표현의 정밀도다.
- LoRA: 기본 가중치는 유지하고 작은 추가 가중치를 학습하는 방식이다. 이번에는 Luna 판독을 2B에 학습했다.
- S1·S2·S3·S4: 전이 후보 검출·관측 프레임 선택·의미 판독·구간 및 레시피 단계 구성이다.
- EG2·KTS: 영상의 시각 특징을 만들고 시간 변화로 구간을 제안하는 기존 경로의 구성 요소다.
- precision·recall·F1: 만든 경계 중 참조와 맞은 비율, 참조 경계 중 찾은 비율, 둘을 함께 반영한 점수다. 이번 참조는 AI다.
- 비열등: 사전에 정한 허용 손실 범위를 넘지 않는다는 뜻이다. 사람 품질이나 서비스 적합성 보장은 아니다.
- 콜드 스타트: 모델·서버를 처음 준비하는 시간이다. 정상 처리량 계산과 별도로 포함해야 한다.
- micro 집계: 영상별 점수를 평균하는 대신 전체 경계의 맞음·놓침·헛방을 합쳐 계산하는 방식이다.
'''
(HERE/'report.md').write_text(body)
verification={'source_files_pinned':len(inputs),'source_commit':manifest['source_commit'],'lora_f1_from_counts_checked':4,
              'final_clip_improvements':sum(v>0 for v in gains),'final_clip_count':len(gains),'new_gpu_runs':0,
              'new_model_calls':0,'lora_dev_gain':round(score['dev']['ckpt_ep2']['f1']-score['dev']['base']['f1'],4),
              'lora_final_gain':round(final['ckpt_ep2']['f1']-final['base']['f1'],4),
              's4_lora_luna_gain_tol5':round(groups['luna:2b_lora']['tol5']['f1']-groups['luna:2b_base9']['tol5']['f1'],4)}
(HERE/'verification.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(verification,ensure_ascii=False))
