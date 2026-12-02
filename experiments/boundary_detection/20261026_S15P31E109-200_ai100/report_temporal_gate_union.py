"""Separate failed persistence report and immutable handoff."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/temporal_gate_union_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/temporal_gate_union_verification_v1/verification.json')['status']=='PASS';table=read(P/'validation_candidates.json');assert not any(x['feasible'] for x in table)
header=(H/'full_mobile_union_report.md').read_text('utf-8').split('![고정 예측')[0]
header=header.replace('# 압축하지 않은 Mobile 특성이 추가 후보를 더 잘 구분하는가','# 주변 시간에도 점수가 유지되는 추가 후보만 남기면 나아지는가').replace('1170D 유한가설 검산 완료·조건실패0/15','시간 지속성 유한가설 검산 완료·조건실패0/15').replace('같은 학습행과 결합규칙에서 full Mobile 방향정보가 이전18D결합을 넘는가','기존18D 추가후보를 시간 지속성으로 거를 때 이전P/R을 유지하는가').replace('동일 frozen cache의1170D 선형모델3개·1171파라미터','선택된18D 고정score·기존추가후보 부분집합만 검사').replace('기존cache1Hz·3L2×600updates·threshold5개=15정책','기존score1Hz·radius3개×gate threshold5개=15정책').replace('fit 전6ebf1f94398311b4aa183a7d35166d9921ffbc79 · full_mobile_union_freeze.json · source blob 일치','평가 전bfc3d21c968231c02278f865e4ee14b3ba3b5280 · temporal_gate_union_freeze.json · source blob 일치').replace('새선형학습3개·encoder/decode/다운로드/API/paid/환경변경0','새학습/encoder/decode/다운로드/API/paid/환경변경0')
body='''![고정 예측과 추가 후보의 결합](figures/linear_union_flow.svg)

**그림 1.** 고정 Mobile을 보존하며 이전18D 추가후보를 부분집합으로만 거르는 새 가설입니다. 이번 조건실패로 새 정책을 선택하지 않았습니다.

## 요약

**쉽게 말하면:** 주변 몇 초에도 높은 점수가 이어져야 한다고 요구하면 헛방만 선택적으로 제거할 수 있을지 봤지만, 검증에서 맞춘 경계도 잃었습니다. 15규칙 모두 이전18D 결합의 정밀도·재현율 유지와 F1상승 조건에 실패했습니다.

## 1. 질문과 범위

앞선1170D 가설의 실패를 보존하고 다른 질문을 새run으로 시험했습니다. 고정18D λ.01/peakthreshold.65의 전체추가117개·검증추가21개를 그대로 고정했습니다. Mobile예측은 전부 남깁니다. 재학습·새peak/NMS·후보 확대는 없습니다.

## 2. 정답 자료

D 미검수 AI 참조·개별 reviewed:false 불변입니다. 초기125클립96원본 중 검증19클립19원본581참조만 선택에 사용했습니다. 과거4의 feature/target/score/선택/평가는 제외했습니다. 공용guard JSON 전체 읽기와 조립사용을 구분합니다. 공식최종6 registry 미확인입니다.

## 3. 방법과 비교 대상

후보 시각의 주변 ±1/2/3개1Hz표본에서 raw18D score최솟값이 gate threshold(.2/.35/.5/.65/.8) 이상이어야 남깁니다. 후보위치·baseline·참조분모·common mask는 바꾸지 않습니다. 부모18D자체지원 i-4..i+3에 최대radius3을 더해도 i-7..i+6으로 common i-11..i+8 안에 있습니다. 실제이웃시각 간격도 따로 검산했습니다.

## 4. 측정 방법

코드·protocol을평가전 원격커밋했습니다. 검증19에서 이전18D 결합 P58.0524/R26.6781/F36.5566% 대비 P/R이상·엄격F증가가 필수입니다. F1/FP/추가수/큰radius/높은gate순 동률처리, 없으면새선택없음입니다. ±1/3/5초 일대일 최대개수 매칭, 선택은±3초입니다. 같은19 반복노출이며 네가족만누적60정책(45+15), 프로젝트전체탐색수아님을 명시합니다.

## 5. 결과

0/15조건통과, selected:null. 새all125선택결과를 계산하지 않았습니다.

| radius | gate threshold | 추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
'''
for x in table:
 m=x['micro']['3'];body+=f"| {x['radius']} | {x['gate_threshold']} | {x['added']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | 불충족 | 1회·validation19 |\n"
body+='''
관찰최고F1(선택아님)은radius1/gate.2의154TP112FP427FN P57.89/R26.51/F36.36%입니다. 이전18D155TP112FP426FN 대비 TP−1/FP변화0으로 실패했습니다. gate.35에서는P58.91%까지오르지만152TP106FP429FN으로재현율26.16%가내려갑니다. 이교환을무손실개선으로부르지않습니다.

## 6. 무엇을 놓쳤나 (사례)

가장느슨한규칙조차맞춘후보를잃어 국소점수지속성만으로 이번표본의FP를선별하지못했습니다. 의미적으로짧은진짜경계인지·AI참조문제인지는 별도검수없이확정하지않습니다. 새선택이없어 사후시각사례나전체125정책선택을추가하지않았습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: common지원26.17%와완화관측상한50.84%라는구조적제약을별도연구질문으로분리할수있습니다. 기존18D의짧은native지원밖/안의효과를명확히나눠야하며 지원확대성과를순수분류기개선으로부르지않습니다. 아직그후속가설은실행/선택하지않았습니다.

## 8. 한계

동일개발검증19반복, 미검수AI참조입니다. 15규칙의실패이며 모든시간문맥모델이나지속성개념이실패했다는뜻은아닙니다. 같은support안에서기존추가후보만거른규칙이므로 재현율유지가엄격하며 진짜짧은신호도제거할수있습니다. 독립평가·의미GT·일반화·운영채택주장없음입니다.

## 9. 재현과 산출물

temporal_gate_union.py와freeze, runs/temporal_gate_union_v1의입력검산·15검증예측·selectionfreeze·빈선택결과를보존합니다. verify_temporal_gate_union.py는commonmask125·후보이웃시계351·baseline/부모후보부분집합285행·Hungarian855행·부모artifactSHA불변을독립검산했습니다. 새학습/encoder/decode/유료/환경변경0입니다.

## 10. 결론과 남은 일

조건실패를보존했고기존연구정책과운영Mobile을유지합니다. 연구는계속진행중이며 Task200을완료하거나MR로자동종료하지않습니다.

## 정정 이력

2026-10-26최초보고. rawrun·검수상태불변. 최고관찰정책을선택으로표시하지않습니다.
'''
(H/'temporal_gate_union_report.md').write_text(header+body,encoding='utf-8')
put(H/'temporal_gate_union_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'FAILED_VERIFIED_RESEARCH_CONTINUES','prefit_source_commit':'bfc3d21c968231c02278f865e4ee14b3ba3b5280','selected':None,'feasible':0,'new_policies':15,'four_family_policy_count':60,'historical4_optimized':False,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False,'next_question':'Explicit support expansion outside common using already trained native-support18D scores; not yet frozen/run'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'temporal_gate_verified','state':'PUBLISHING','run_id':'temporal_gate_union_v1','current_action':'지속성15규칙0/15실패·독립검산완료·실패보존','progress':{'completed':15,'total':15,'unit':'사전규칙'},'latest_result':{'selected':None,'feasible':0,'four_family_policy_count':60,'paid_calls':0},'evidence_paths':['temporal_gate_union_report.html','runs/temporal_gate_union_verification_v1/verification.json'],'next_action':'MR본문readback후지원확대질문을별도설계','limitations':['미검수AI참조','반복개발검증19','운영교체0']})
print('TEMPORAL_GATE_REPORT_READY')
