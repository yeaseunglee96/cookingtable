"""Progress/completion report from measured receipts, using shared P renderer."""
from pathlib import Path
import json,hashlib
from datetime import datetime,timezone
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def pct(v):return f'{100*v:.2f}%'
now=datetime.now(timezone.utc).isoformat()
extract=H/'runs/feature_extract_v1';progress=read(extract/'progress.json');complete=(extract/'completion.json').exists()
rows=read(extract/'receipts.json');done=len(rows)
comparison=H/'runs/frozen_compare_v2/results.json';has_result=comparison.exists()
metricrows='| 준비 중 | 60장/분(1Hz) | 미측정 | 미측정 | 미측정 | 새 품질 평가 아직 미완료 |'
result_explanation='품질 결과를 아직 보고하지 않습니다. 아래 수치는 입력·스모크·진행 실측이며 모델 개선 성과가 아닙니다.'
quality_bullet='**품질 비교는 준비 중입니다.** 입력·스모크 실측을 개선 성과로 해석하지 않습니다.'
split_table='분할별 품질은 미측정입니다.'
if has_result:
 result=read(comparison);metricrows='\n'.join(f'| {mask} · {method} | 60장/분(1Hz) | {pct(v["micro"]["3"]["precision"])} | {pct(v["micro"]["3"]["recall"])} | {pct(v["micro"]["3"]["f1"])} | 고정 정책 1회·개발125클립 |' for mask,scopes in result.items() for method,v in scopes['all_development'].items())
 result_explanation='strict는 모든 모델에 동일한 전체 문맥 지원 마스크를 적용한 주 비교입니다. historical_point_sensitivity는 과거 점 지원 마스크의 별도 민감도 분석이며 후보 선택에 쓰지 않습니다. 마스크가 막은 참조도 FN 분모에 남으므로 낮은 재현율을 모델 품질만의 문제로 해석할 수 없습니다.'
 a=result['strict']['all_development']['mobile'];b=result['strict']['all_development']['fixed_rescue']
 quality_bullet=f'**고정 추가 후보의 이득은 작고 정밀도와 교환됩니다.** 주 비교 F1 {pct(a["micro"]["3"]["f1"])}→{pct(b["micro"]["3"]["f1"])}; TP {a["micro"]["3"]["tp"]}→{b["micro"]["3"]["tp"]}, FP {a["micro"]["3"]["fp"]}→{b["micro"]["3"]["fp"]}. 운영 승격 근거로 사용하지 않습니다.'
 split_table='| 분할 · 방법 | TP | FP | FN | 정밀도 ±3초 | 재현율 ±3초 | F1 ±3초 |\n|---|---:|---:|---:|---:|---:|---:|\n'+'\n'.join(f'| {scope} · {method} | {v["micro"]["3"]["tp"]} | {v["micro"]["3"]["fp"]} | {v["micro"]["3"]["fn"]} | {pct(v["micro"]["3"]["precision"])} | {pct(v["micro"]["3"]["recall"])} | {pct(v["micro"]["3"]["f1"])} |' for scope in ('train','validation') for method,v in result['strict'][scope].items())
coverage_path=H/'runs/support_coverage_v1/summary.json'
coverage='전체 문맥이 허용하는 관측 기회와 완화된 최대 재현율 상한은 특성 추출 후 별도 계측합니다.'
reference_count='point-valid 전체를 FN분모에 유지'
if coverage_path.exists():
 x=read(coverage_path)['all_development'];s=x['masks']['strict'];p=x['masks']['historical_point_sensitivity']
 reference_count=f'전체 후보{x["raw_references"]}개 중 point-valid {x["eligible_point_references"]}개; mask제외{x["masked_point_references"]}개'
 coverage=f'개발125클립의 전체 {x["samples"]}표본 중 strict {s["eligible_samples"]}개({pct(s["eligible_fraction"])})와 point {p["eligible_samples"]}개({pct(p["eligible_fraction"])})가 유효합니다. point-valid 참조 {x["eligible_point_references"]}개 전체를 분모로 유지합니다. strict ±3초 완화 오라클 재현율 상한은 {pct(s["opportunity"]["3"]["relaxed_recall_ceiling"])}입니다. 오라클은 모든 허용 표본을 동시에 내보내고 피크·NMS 제약을 무시하므로 실제 모델 성능이 아닙니다.'
smoke=read(H/'runs/feature_smoke_v1/completion.json')
status=('개발 비교·독립 집계 검증 완료' if (H/'runs/result_verification_v1/verification.json').exists() else'개발 비교 완료·검증 중') if has_result else f'신규 특성 추출 {done}/64 완료·품질 미측정'
processing='기존 특성을 보존하고 모자란64클립을 같은 방법으로 처리했습니다.' if complete else'기존 특성을 보존하고 모자란64클립만 같은 방법으로 처리하고 있습니다.'
next_steps='신규 특성64개와 기존65개의 실제 해시 manifest·고정125클립 비교·지원 상한을 검증했습니다. 과거 평가4개를 계속 분리해 보존하고, 추가 학습 가설이 필요하면 별도 사전 프로토콜을 작성합니다.' if has_result else'신규 특성64개를 마치면 기존65개와 합친 실제 해시 manifest를 검증하고 고정125클립 비교·지원 상한을 실행합니다. 결과를 보존한 뒤 추가 학습 가설이 필요하면 별도 사전 프로토콜을 작성합니다.'
historical='과거 평가4개는 초기 품질 비교에서 보류했습니다.'
if (H/'runs/full_coverage_verification_v1/verification.json').exists():
 full=read(H/'runs/full_coverage_verification_v1/verification.json');h4=read(H/'runs/historical4_confirm_v1/results.json');hc=read(H/'runs/historical4_coverage_v1/summary.json')['historical_exposed_confirmation']
 status='100원본·129클립 전체 확인 및 독립 집계 검증 완료'
 historical='''**과거 노출4클립 별도 확인:** 초기125 결과를 본 뒤 조율 지시에 따라 동일 정책을 재선택 없이 적용했습니다. historical4_freeze.json에 부모125 결과 SHA·동일 정책 SHA·범위만 바꾼 AST main을 실행 전에 고정했습니다. 4개는 과거 공개된 자료이며 독립 holdout이 아닙니다.

| 과거4 방법 | TP | FP | FN | 정밀도 ±3초 | 재현율 ±3초 | F1 ±3초 |
|---|---:|---:|---:|---:|---:|---:|
'''+ '\n'.join(f'| {method} | {v["micro"]["3"]["tp"]} | {v["micro"]["3"]["fp"]} | {v["micro"]["3"]["fn"]} | {pct(v["micro"]["3"]["precision"])} | {pct(v["micro"]["3"]["recall"])} | {pct(v["micro"]["3"]["f1"])} |' for method,v in h4['strict']['historical_exposed_confirmation'].items())
 historical+=f'\n\n과거4의 point-valid 참조92개 전체를 FN 분모에 유지했습니다. strict 지원730/2733표본={pct(hc["masks"]["strict"]["eligible_fraction"])}이고 ±3초 완화 상한50/92={pct(hc["masks"]["strict"]["opportunity"]["3"]["relaxed_recall_ceiling"])}입니다. 별도 Hungarian144행·마스크849·참조8 검사 통과. 초기125와 교집합0인4원본을 합쳐 **129클립/100원본 전체 성공, 남은 보류·실패 클립0**입니다. 상태IO 실패 시도1회는 별도 보존하며 품질 실패 클립으로 세지 않습니다.\n\n전체 합산은 설명용 산술 요약으로만 제공합니다. 주 비교125 및 과거노출4의 분리를 유지합니다. 전체 point-valid 참조5100개, strict18334/70010표본={pct(full["coverage"]["masks"]["strict"]["eligible_fraction"])}·완화 ±3초 상한2596/5100={pct(full["coverage"]["masks"]["strict"]["opportunity"]["3"]["relaxed_recall_ceiling"])}. 합산 Mobile F1 {pct(full["combined_descriptive_metrics"]["strict"]["mobile"]["micro"]["3"]["f1"])}→rescue {pct(full["combined_descriptive_metrics"]["strict"]["fixed_rescue"]["micro"]["3"]["f1"])}를 독립 평가 성과로 사용하지 않습니다.'
 next_steps='전체129클립/100원본 확인을 마쳤습니다. 초기125 원결과와 과거 노출4를 분리한 인계를 조율 세션에 전달합니다. 추가 개선을 진행할 경우 별도 사전 프로토콜에서 가설·예산·선택 범위를 고정합니다.'
svg='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 225" role="img" font-family="Pretendard,sans-serif"><title>AI100 개발 비교의 입력과 보류 범위</title><desc>원본100개에서 최신129클립을 고정하고 기존65캐시는 보존하며 신규64개를 추출한다. 초기 비교125개와 과거 평가4개를 분리한다.</desc><defs><marker id="arrow" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0 0L7 3L0 6" fill="none" stroke="#77628e"/></marker></defs><g stroke="#b4a1cc" stroke-width="2" fill="none"><path class="flow-line" d="M245 105H318M540 105H613M835 105H908" marker-end="url(#arrow)"/></g>'''
for k,(x,a,b) in enumerate([(15,'원본 100개','최신 manifest 129클립'),(320,'캐시 65 + 신규 64','기존 경로·가중치·PTS 고정'),(615,'초기 비교 125클립','학습106 · 검증19 / 추가학습0'),(910,'과거 노출 4클립','별도 확인 완료 / 독립성 없음')],1):
 svg+=f'<g data-step="{k}" data-label="{a}"><rect x="{x}" y="35" width="230" height="140" rx="13" fill="#faf7fd" stroke="#b4a1cc"/><text x="{x+115}" y="87" text-anchor="middle" font-size="23" fill="#51346f">{a}</text><text x="{x+115}" y="123" text-anchor="middle" font-size="15" fill="#463d4d">{b}</text></g>'
svg+='<text x="600" y="210" text-anchor="middle" font-size="16" fill="#604c70">모든 7735구간 reviewed:false 유지 · 미검수 AI 참조 · 공식 최종평가 아님</text></svg>'
(H/'figures').mkdir(exist_ok=True);(H/'figures/flow.svg').write_text(svg,'utf-8')
body=f'''# 기존 경계 개선 후보는 AI100 개발 자료에서도 도움이 되는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · {status} |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1; -193·-198 연계 |
| 질문 | 사람 검수16편에서 만든 고정 개선 후보가 AI100 개발 자료에도 적용되는가 |
| 대상 | 원본100개·129클립·69968.40초·7735 AI구간; 초기125/96원본 + 과거노출4/4원본 별도 확인 |
| 정답 성격 | D 기계·AI 참조 · index.csv 값 unreviewed_ai_only · 전체 reviewed:false |
| 평가 층 | 후보 위치; 사람 의미 정답의 정확도 아님 |
| 판독 주체 | 로컬 고정 차분 TCN·MobileNet576 임베딩 MLP·RTP-inspired 규칙; 추가학습0 |
| 매칭 · 허용 오차 | 최대 개수 일대일 ±1·3·5초; 주 비교 ±3초 |
| 예산 | 1Hz=분당60장·고정65캐시 보존·신규64개만1회 추출·추가 후보 튜닝0 |
| 기준선 · 상한 | frozen TCN·frozen MobileNet; 모든 허용 표본을 내는 완화 관측 오라클 |
| 비교 기준 | 이전 -193 frozen MobileNet 대비 recursive width2/delta0.02 추가 후보 |
| 개발 · 평가 분할 | train77원본/106클립 · validation19/19 · 과거 노출 test4/4 별도 확인; 공식 최종6 목록 미확인 |
| 코드 · 자료 | 로컬 미커밋 작업본; comparison_freeze_v2.json의 실행·평가 코드 SHA와 체크포인트 SHA |
| 모델 · 비용 | 외부 모델 호출0회·다운로드0·유료 실행0·기존 로컬 가중치·환경 사용 |

![AI100 입력과 비교 범위](figures/flow.svg)

**그림 1.** AI100 전체129클립을 확인하되 첫 품질 비교125클립과 과거 노출4클립의 결과를 분리합니다.

## 요약

**쉽게 말하면:** 실제 영상은 모두 이 컴퓨터에 있어 새로 내려받지 않아도 됩니다. {processing} 이 자료의 AI 라벨은 사람이 검수한 정답이 아니며, 공식 최종평가 성과로 사용하지 않습니다.

- **입력129클립·100원본의 신원과 미검수 상태를 확인했습니다.** 실제 영상25,332,922,523bytes를 로컬에서 SHA 검증했습니다.
- **특성 스모크2클립이 통과했습니다.** 기존 캐시의 PTS·차분·지원 구간·임베딩이 일치했고 신규 클립 재디코딩 RGB·PTS도 일치했습니다.
- {quality_bullet}
- **제안 (팀 결정 전):** 고정 비교와 지원 가용률을 함께 검증한 뒤 다음 가설을 결정합니다. 운영 승격 판단은 아직 없습니다.

## 1. 질문과 범위

사용자 지시로 [이전 사람 검수·영상표현 실험](../20261026_S15P31E109-193_reviewed_resume/video_report.html)에서 AI100 개발 비교로 전환했습니다. AI100을 보고 새 설정을 고르는 대신 이전 frozen 모델과 하나의 고정 RTP 후보를 먼저 비교합니다. 사람 검수16편의 성과와 AI100의 미검수 AI 일치도를 합산하지 않습니다.

## 2. 정답 자료

| 정답 세트 | 영상 | 경계 | 분당 경계 | 성격 |
|---|---:|---|---|---|
| 최신 AI100 | 원본100/클립129 | 7735구간의 후보 중 closed guard 통과분; 별도 집계 | 집계 후 보고 | D 미검수 AI 참조 |
| 초기 개발 비교 | 원본96/클립125 | {reference_count} | 경계 정의·분모는 아래 설명 | 사람 정답 아님 |

최신 manifest에 포함된 클립만 사용합니다. 30초 계산 창 경계·클립 가장자리 ±1초의 closed unknown은 양성·음성으로 학습하거나 평가하지 않습니다. 개별 reviewed:false·빈 작성자·미완료 상태와 원래 CSV/JSON은 변경하지 않습니다. 세부 OID·라벨 경로는 runs/input_audit_v1/clips.json과 runs/allocation_v2/allocation.json에 모두 있습니다.

신규64클립은 새 원본50개(학습47·검증3)와 기존 학습2원본의 추가 클립을 포함해52원본에 걸칩니다. 원본 단위 분할 교집합은0이며, broad collection/playlist 그룹을 독립 주방·촬영원으로 간주하지 않습니다.

## 3. 방법과 비교 대상

| 이름 | 무엇을 하는가 | 역할 |
|---|---|---|
| frozen 차분 TCN | 45차분+valid+시간차분92입력·고정 가중치·threshold0.55 | 기준선 |
| frozen MobileNet MLP | 576임베딩의 짧은 문맥과 고정 TCN 후보 확인·threshold0.25 | 비교 기준 |
| fixed rescue | recursive width2/delta0.02 후보를 MobileNet 예측에서3초 넘게 떨어진 위치에만 추가 | 제안 |
| 지원 오라클 | 모든 유효 표본을 후보로 내고 개수 최대 매칭 | 상한 |

TCN·MLP·encoder·전처리·임계값을 고정합니다. 이전 사람 개발6fold 중5개에서 recursive w2/.02,1개에서 localpeak w8/.02가 선택됐다는 이력을 보존하고 이번에는 recursive 하나만 사전 고정합니다. [UBoCo 원문](https://arxiv.org/html/2111.14799v2)에서 동기를 얻은 자체 적용이며 BoCo 학습·논문 재현이 아닙니다.

## 4. 측정 방법

점 참조는 closed guard를 통과해야 합니다. 주 비교는 모든 방법에 공통으로 표본 인덱스 i-11..i+8 전체 지원 구간이 라벨 범위 안에 있고 unknown과 겹치지 않도록 제한합니다. 이는 TCN·이전 차분·MLP·인접 피크의 문맥을 포함하는 보수적 구간입니다. 차분의 첫 무효 표본과 클립 양끝도 배제합니다.

{coverage}

정밀도는 맞은 후보/전체 후보, 재현율은 맞은 참조/유효 참조, F1은 조화평균입니다. ±1·3·5초에서 동일한 일대일 매칭을 사용합니다. 짧은 구간은 AI 구간 길이≤3초의 인접 경계로 정의합니다. FP/분은 eligible sample수/60 기준의 표본 시간 대용치이며 실제 연속 관측 시간으로 주장하지 않습니다.

## 5. 결과

| 방법 | 분당 판독 프레임 | 정밀도 ±3초 | 재현율 ±3초 | F1 ±3초 | 반복 수 · 범위 |
|---|---|---|---|---|---|
{metricrows}

{result_explanation}

{split_table}

{historical}

특성 추출 진행 스냅샷 {now}: **{done}/64클립**, 처리 영상 {sum(x['duration_s'] for x in rows):.2f}초, decode {sum(x['decode_s'] for x in rows):.3f}초, CUDA embedding {sum(x['embedding_s'] for x in rows):.3f}초. 이는 완료된 클립 합계이며 전체 완료나 end-to-end 모델 속도가 아닙니다. 스모크100표본의 decode {smoke['decode_s']:.3f}초·embedding {smoke['embedding_s']:.3f}초·setup {smoke['setup_s']:.3f}초; torch peak {smoke['max_torch_allocated_bytes']}bytes. 전체 driver/NVDEC 메모리는 측정하지 않았습니다.

## 6. 무엇을 놓쳤나 (사례)

새 AI100 품질 사례와 원인 비율은 아직 분석하지 않았습니다. 입력·마스크만으로 실제 사건 의미나 모델 오류 원인을 추정하지 않습니다. 전체 문맥 지원이 막힌 참조는 관측 기회 제약으로 별도 계측하며 FN에서 지우지 않습니다.

## 7. 다음 단계에 주는 것 (제안)

{next_steps} 과거 평가4개는 이번 학습·선택에 사용하지 않았으며 공식 최종평가로 해석하지 않습니다.

## 8. 한계

전체 AI 라벨 미검수이며 일치도는 사람 정답 정확도가 아닙니다. Task128은 validation 선택 후 test4를 이미 평가·공개했으므로 미노출 holdout이 아닙니다. Task193의 sealed는 당시 재평가·선택 제외라는 의미였으며 정정 addendum을 추가했습니다. Flora 결과파일53클립(신규64중23) 존재가 prior inference 노출 증거이며 파일 부재는 미노출 증명이 아닙니다. 공식 최종6 OID 목록 미확인으로 AI100과 비중복을 보장할 수 없습니다. AI100을 공식 최종평가로 쓰지 않습니다.

## 9. 재현

```powershell
python experiments/boundary_detection/20261026_S15P31E109-200_ai100/verify_preflight.py
& 'C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe' experiments/boundary_detection/20261026_S15P31E109-200_ai100/features.py --phase extract --run feature_extract_v1
& 'C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe' experiments/boundary_detection/20261026_S15P31E109-200_ai100/compare_retry.py --run frozen_compare_v2
& 'C:/Users/SSAFY/miniforge3/envs/computer_vision/python.exe' experiments/boundary_detection/20261026_S15P31E109-200_ai100/confirm_historical4.py --run historical4_confirm_v1
```

위 run은 존재 시 덮어쓰기를 거부합니다. 이미 실행 중인 명령을 중복 실행하지 않습니다. 기존 캐시·라벨·매체는 읽기 전용입니다.

| 항목 | 값 |
|---|---|
| 입력 해시 | manifest 4f709fed2a376d0b822ec33589518dd25b2b98201f0e29a437bfb8e2745eb731 |
| 설정 파일 | comparison_freeze_v2.json·runs/allocation_v2/protocol.json |
| 결과 위치 | runs/frozen_compare_v2·runs/historical4_confirm_v1·runs/full_coverage_verification_v1 |
| 검증 | preflight560+4건·초기125 Hungarian4500행·과거4 Hungarian144행·전체129/100교집합/집계 PASS; 원본 JSON 보존 |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 2026-10-26 | test4 노출 이력 | -128의 평가·공개 원문 확인 | 독립 미노출 주장 금지, 현재 선택 제외는 유지 |
| 2026-10-26 | 신규 클립/원본 단위 | 64신규클립은50신규+2기존원본 | 분할·입력 변경0; 정확한 분모52원본 병기 |
| 2026-10-26 | allocation_v1 실패 | null 분류값을 표시 문자열로 비교한 요약 오류 | max() 실패 보존, v2 멤버십 대조; 품질 전 수정 |
| 2026-10-26 | comparison freeze v2 | 신규cache null metadata 사전 처리 | 설정·모델·마스크 변경0, v1원본 보존, 품질 미실행 상태에서 수정 |
| 2026-10-26 | 비교 v1 상태 저장 실패 | 82/125 처리 후 live_status atomic replace WinError5 | 모델 품질 실패 아님; 원본 보존, IO만 최대40회 대기 재시도 wrapper로 동일core v2 실행; v2 실제 재시도0회 |
| 2026-10-26 | 과거 노출4개 재사용 확인 | 전체100원본 범위 완료 조율 지시 | 125결과·정책 불변, 4개 별도 사전 protocol/검산, 독립holdout 주장 없음 |
'''
(H/'method_report.md').write_text(body,'utf-8')
print(status)
