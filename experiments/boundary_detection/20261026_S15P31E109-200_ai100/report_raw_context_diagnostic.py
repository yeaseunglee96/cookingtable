"""Publish the frozen diagnostic without revising historical benchmark results."""
from pathlib import Path
import json,hashlib
from datetime import datetime,timezone
H=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n','utf-8')
P=H/'runs/raw_context_diagnostic_v1';r=read(P/'results.json');receipts=read(P/'receipts.json');completion=read(P/'completion.json');verification=read(H/'runs/raw_context_diagnostic_verification_v1/verification.json');drift=read(P/'archived_control_drift.json')
labels={'full_annotation_context':'기존 엄격 라벨 문맥','known_label_raw_context':'라벨 point + 실제 긴 입력','legacy_point_only':'기존 point만 제한'}
flow='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 210" font-family="Pretendard,sans-serif"><title>라벨 문맥과 실제 입력의 분리 진단</title><desc>같은 캐시와 모델을 고정하고 세 마스크를 비교한 뒤 독립 검산한다.</desc><defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#7652bb"/></marker></defs>'''
for j,(title,sub) in enumerate([('고정 입력·모델','125클립 · 같은 가중치'),('세 허용 위치','라벨 제한 / 입력 유효성'),('한 번씩 CPU 추론','같은 점수 · 고정 임계값'),('독립 검산·분리 보고','기존 primary 유지')],1):
 x=15+(j-1)*300;flow+=f'<g data-step="{j}" data-label="{title}"><rect x="{x}" y="55" width="270" height="110" rx="12" fill="#fff" stroke="#7652bb"/><text x="{x+135}" y="99" text-anchor="middle" font-size="23">{title}</text><text x="{x+135}" y="135" text-anchor="middle" font-size="17">{sub}</text></g>'
 if j<4:flow+=f'<path class="flow-line" d="M{x+271} 110H{x+296}" stroke="#7652bb" marker-end="url(#a)"/>'
flow+='</svg>'; (H/'figures/raw_context_diagnostic_flow.svg').write_text(flow,'utf-8')
summary={}
for k in r:
 summary[k]={}
 for scope in ('all_development','train','validation'):
  rows=[x for x in receipts if scope=='all_development' or x['split']==scope];summary[k][scope]={'eligible_samples':sum(x['masks'][k]['eligible_samples'] for x in rows),'opportunity_matches_3s':sum(x['masks'][k]['opportunity_matches_3s'] for x in rows),'references':sum(x['references'] for x in rows),'metric3':r[k][scope]['micro']['3']}
body='''# 라벨 문맥 제한과 실제 입력 가용성을 구분하면 무엇이 달라지는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · 고정 진단·독립 검산 완료 |
| Jira | S15P31E109-200 · Story -31 · Epic -1 · MR !96 |
| 질문 | 기존 성능이 긴 라벨 문맥 제한과 물리적 입력 가용성에 얼마나 민감한가 |
| 대상 | 개발125클립96원본 · 동일 point-valid 참조5008개 |
| 정답 성격 | 사용자 사용승인 AI100 참조 · reviewed:false 유지 · 출처/상태는 품질등급 아님 |
| 평가 층 | 노출된 개발자료의 별도 입력 가용성 진단 · 독립 최종평가 아님 |
| 판독 주체 | 고정 TCN + Mobile Verifier CPU 추론 · 새 의미 판독 없음 |
| 매칭 · 허용 오차 | 최대 대응 수 일대일 ±1/3/5초 · 주 지표 ±3초 |
| 예산 | 125클립 · CPU4스레드 · base/공유 verifier 각 1회/클립 · soft300초 |
| 기준선 · 상한 | 같은 모델의 기존 strict/point 재생 대조군 · 지원 기회 상한은 성능 아님 |
| 개발 · 평가 분할 | train106/77원본 · validation19/19원본 · 과거 test4 제외 |
| 코드 · 자료 | raw_context_diagnostic.py · verify_raw_context_diagnostic.py · freeze_v2 SHA 고정 |
| 모델 · 비용 | 기존 가중치/캐시 · 학습·encoder·decode·API·유료 호출0 |

![세 마스크 고정 진단 흐름](figures/raw_context_diagnostic_flow.svg)

**그림 1.** 입력·가중치·임계값은 유지하고 예측 허용 위치를 분리한 진단입니다. 기존 primary 기준 변경이나 새 모델 채택을 뜻하지 않습니다.

## 요약

**쉽게 말하면:** 긴 구간의 라벨이 불명확하다는 이유로 예측을 막은 위치 중에도 실제 모델 입력은 존재했습니다. 같은 모델에서 이 두 제한을 분리하자 전체 재현율은23.88%에서70.07%로, 정밀도는63.58%에서59.07%로 바뀌었습니다. 이는 모델을 개선한 결과가 아니라 평가 허용 위치를 바꾼 민감도입니다. 기존 엄격 기준의 결과를 보존합니다.

## 1. 질문과 범위

라벨 문맥의 known 여부와 특징 입력의 물리적 유효성을 구분합니다. 기존 full annotation context는 긴 라벨 문맥을 요구하는 보수적 평가 규칙이며, 해당 위치에서 RGB나 특징이 없다는 뜻은 아닙니다. 이번 진단은 그 차이를 같은 모델 안에서 측정합니다.

## 2. 정답 자료

기존 AI100 개발125클립96원본과 point-valid 참조5008개를 그대로 사용했습니다. train4427개, validation581개이며 모든 마스크에서 FN 분모를 동일하게 유지합니다. project SHA와 reviewed:false를 확인하고 라벨·체크박스·분할·가중치를 바꾸지 않았습니다. AI 참조 사용은 사용자 승인 범위이며 사람 정답으로 승격하지 않습니다.

## 3. 방법과 비교 대상

기존 엄격 마스크는 i-11..i+8 전체의 라벨 coverage/closed unknown 제한, difference_valid와 인덱스 범위, point support 제한을 요구합니다. 신규 진단은 point support의 동일 라벨 제한과 실제 i-11..i+8 입력 범위·difference_valid·embedding_valid를 요구하되 긴 이웃 라벨이 known일 필요는 없습니다. 기존 point 대조군은 긴 입력 유효성을 별도 강제하지 않아 clip padding이나 이웃 invalid 입력을 포함할 수 있습니다.

TCN과 Verifier 가중치·정규화·제안 임계값0.1/NMS1초·최종 임계값0.25/NMS3초를 고정했습니다. base를 클립당 한 번 계산하고 세 마스크의 제안 인덱스 합집합을 Verifier에 한 번 넣었습니다. 같은 위치의 점수가 같도록 공유한 뒤 각 마스크 자신의 제안만 사용했습니다. 새 학습·탐색·선택은 없습니다.

## 4. 측정 방법

같은 참조에 ±1/3/5초 최대 대응 수 일대일 매칭을 적용했습니다. 별도 검증기는 scalar 구간 판정으로375개 마스크를 재구성하고375개 제안/최종 peak,1125개 Hungarian 집계,375개 지원 기회 상한을 확인했습니다. 모든 eligible timestamp와 참조의 최대 매칭은 위치상 도달 가능한 기회 상한일 뿐 모델이 그 경계를 맞힌 수가 아닙니다.

## 5. 결과

| 범위 | 허용 위치 조건 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---:|---:|---|
'''
for scope,title in [('all_development','전체 개발125'),('validation','검증19')]:
 for k in r:
  m=r[k][scope]['micro']['3'];body+=f"| {title} | {labels[k]} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | 고정 조건1회 · 새 선택0 |\n"
body+='''
| 전체 개발125 허용 위치 | eligible sample | 지원 기회 상한 ±3초 | 동일 참조 분모 | 반복 수 · 범위 |
|---|---:|---:|---:|---|
'''
for k in r:
 s=summary[k]['all_development'];body+=f"| {labels[k]} | {s['eligible_samples']} | {s['opportunity_matches_3s']} | {s['references']} | 고정 마스크1회 |\n"
body+='\n엄격 기준에서 긴 라벨 제한을 분리한 진단으로 TP는2313개, FP는1746개 증가했습니다. 예측 허용 위치의 확장은 기존 예측을 모두 보존하는 추가 연산이 아니므로 NMS·경쟁 관계도 함께 바뀝니다. 이 차이를 순수 classifier 개선이나 신규 독립 표본의 일반화로 해석하지 않습니다.\n'
body+='\n## 6. 무엇을 놓쳤나 (사례)\n\n이번에는 새 영상 의미 판독을 하지 않았습니다. raw-context에서 제외되고 point에서는 허용된 위치는 clip 가장자리·긴 이웃 입력 유효성의 영향이며, 라벨 오류나 조리 의미의 실패로 자동 분류하지 않습니다. 정확한 OID·마스크·제안 위치는 receipts/predictions에 보존했습니다.\n'
body+='\n## 7. 다음 단계에 주는 것 (제안)\n\n제안: 향후 평가 계약은 정답을 판정할 수 있는 중심 위치와 추론에 사용할 입력의 유효성을 각각 명시해야 합니다. 현재 primary를 소급 변경하지 않고 별도 계약 결정이 있을 때 이번 근거를 활용합니다. 모델 개선 주장은 동일 계약 안의 비교로 한정합니다.\n'
body+='\n## 8. 한계\n\n이미 여러 번 노출된 개발 검증자료이며 새 독립 최종평가가 아닙니다. 새 마스크 조건1개를 추가해 추적 외부 노출122, 내부 선택30을 기록하고 재생 대조군2개를 구분했습니다. 이는 프로젝트 전체 모든 실험의 수가 아닙니다. 지원 기회 상한·AI 참조 정확도·운영 성능은 서로 다릅니다. 비교 가능한 기존 CPU 재생은 과거 GPU 및 torch 버전과 다르므로 기기만의 효과를 주장하지 않습니다.\n'
body+='\n## 9. 재현과 산출물\n\n사전 원격 고정 커밋018e3d2f32754872b9fcbb76d94e905d181ce741 이후 실행했습니다. 초안 freeze에서 검증 helper가 NMS 인자를 받지 않는 점을 실행 전에 발견하고 별도 radius 구현과 freeze_v2로 수정했습니다. 초안도 보존했으며 활성 프로토콜은 v2입니다. run의 protocol/source/input SHA는 독립 검증 시에도 동일했습니다.\n'
body+=f"\nCPU run body는{completion['run_body_wall_s']:.3f}초, process CPU는{completion['run_body_process_CPU_s']:.3f}초였습니다. checkpoint load 이후의 cache SHA/read·추론·마스크·매칭·직렬화를 포함하고 import/checkpoint 역직렬화/사전 SHA 검사는 제외합니다. GPU 초기화는 false, paid 호출0입니다. 엄격/point 대조군의 과거 예측 집합 일치는 각각{sum(x['equal'] for x in drift['full_annotation_context'])}/125 및{sum(x['equal'] for x in drift['legacy_point_only'])}/125입니다. saved score와 독립 mask/peak/matching 검증이며 별도 encoder나 가중치 수치 재추론 검증은 아닙니다.\n"
body+='\n## 10. 결론과 남은 일\n\n기존 낮은 재현율에는 긴 라벨 문맥 제한의 영향이 크게 포함돼 있었습니다. 실제 긴 입력을 요구해도 같은 모델이 전체 R70.07%를 보였지만 P59.07%이며, 검증19 P51.92%입니다. 기준 변경의 진단으로 보존하고 운영 모델·primary 기준·라벨은 유지합니다. Task200은 진행 중입니다.\n\n## 정정 이력\n\n2026-10-26 최초 보고. 긴 라벨 문맥 제외를 RGB 부재 또는 TCN 추론 불가능으로 해석하지 않습니다. freeze 초안의 검증 helper 수정은 새 점수 실행 전에 처리하고 두 초안을 모두 보존했습니다.\n'
(H/'raw_context_diagnostic_report.md').write_text(body,'utf-8')
put(H/'raw_context_diagnostic_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'VERIFIED_DIAGNOSTIC_PRIMARY_UNCHANGED','summary':summary,'verification':verification,'control_equal_clips':{k:sum(x['equal'] for x in v) for k,v in drift.items()},'outer_tracked':122,'inner_tracked':30,'new_condition':1,'replay_controls':2,'model_improvement_claim':False,'coordination_delivery':'Not attempted while coordination fullyIdle:false; earlier unknown request preserved, no resend','MR':'https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/96'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'raw_context_diagnostic_verified','state':'PUBLISHING','run_id':'raw_context_diagnostic_v1','current_action':'같은 모델의 긴 라벨 문맥/실제 입력 유효성 분리 진단·독립 검산 완료','progress':{'completed':125,'total':125,'unit':'개발 클립'},'latest_result':{'raw_context_all_micro3':r['known_label_raw_context']['all_development']['micro']['3'],'raw_context_validation_micro3':r['known_label_raw_context']['validation']['micro']['3'],'primary_unchanged':True,'tracked_outer':122,'tracked_inner':30,'paid_calls':0},'evidence_paths':['raw_context_diagnostic_report.html','raw_context_diagnostic_handoff.json','runs/raw_context_diagnostic_verification_v1/verification.json'],'next_action':'동일 MR/Jira에 진단 근거 보존; 평가 계약 결정은 별도 조율','limitations':['모델 개선 성과 아님','노출된 개발 검증자료','운영 교체0']})
print(json.dumps({'summary':summary,'completion':completion,'control_equal':{k:sum(x['equal'] for x in v) for k,v in drift.items()}},ensure_ascii=False))
