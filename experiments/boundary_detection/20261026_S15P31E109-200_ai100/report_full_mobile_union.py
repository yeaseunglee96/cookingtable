"""Report a failed finite hypothesis without selecting a retrospective winner."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
H=Path(__file__).resolve().parent;R=H.parents[2];P=H/'runs/full_mobile_union_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/full_mobile_union_verification_v1/verification.json')['status']=='PASS'
table=read(P/'validation_candidates.json');assert len(table)==15 and not any(x['feasible'] for x in table);best=max(table,key=lambda x:x['micro']['3']['f1']);m=best['micro']['3'];training=read(P/'training_receipts.json')
old=(H/'linear_union_report.md').read_text('utf-8');header=old.split('![고정 예측')[0]
header=header.replace('# 학습score는 기존 Mobile 예측을 보존할 때 도움이 되는가','# 압축하지 않은 Mobile 특성이 추가 후보를 더 잘 구분하는가').replace('유한 결합회차 검증 완료·개발 tradeoff·운영 미채택','1170D 유한가설 검산 완료·조건실패0/15·운영 미채택').replace('단독18D가 실패했어도 고정 Mobile에 먼 후보만 추가하면 상호 보완적인가','같은 학습행과 결합규칙에서 full Mobile 방향정보가 이전18D결합을 넘는가').replace('고정 Mobile 예측 + 이미 학습된18D3모델 score; 이번 optimizer/encoder 실행0','동일 frozen cache의1170D 선형모델3개·1171파라미터').replace('기존1Hz=분당60장 cache·추가 프레임판독0·3score×5threshold=15조합','기존cache1Hz·3L2×600updates·threshold5개=15정책').replace('실행 전 source b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039 · linear_union_freeze.json · 실행시blob일치assert','fit 전6ebf1f94398311b4aa183a7d35166d9921ffbc79 · full_mobile_union_freeze.json · source blob 일치').replace('새학습/미디어decode/다운로드/API/paid/서버변경0','새선형학습3개·encoder/decode/다운로드/API/paid/환경변경0')
body='''![고정 예측과 추가 후보의 결합](figures/linear_union_flow.svg)

**그림 1.** 같은 원예측 보존 규칙에서 특성 차원만 확장한 별도 가설입니다. 조건 실패로 새1170D정책을 선택하지 않았습니다.

## 요약

**쉽게 말하면:** 영상 특성을 더 많이 넣어도 추가 후보의 헛방을 충분히 줄이지 못했습니다. 이전18D 결합의 정밀도·재현율을 함께 유지하는 정책은15개 중0개였습니다. F1만 높은 관찰 결과를 사후 선택하지 않습니다.

## 1. 질문과 범위

학습 사례12개에서 반복 움직임과 국소 물체·활동 변화가 함께 보였습니다. 압축18D가 버린 frozen Mobile 방향정보를 보존하면 구분이 좋아질지 별도run으로 시험했습니다. 관찰은 가설의 동기이며 의미 정답이나 인과 증거가 아닙니다. 이전 run을 확대하거나 다시 선택하지 않았습니다.

## 2. 정답 자료

D 미검수 AI 참조·개별 reviewed:false를 유지했습니다. 배정 학습106클립77원본 중 실제 정규화/loss88클립71원본38374행, 검증19클립19원본581참조입니다. 과거4는 feature/target/score/fit/선택/평가에 제외했고, 공용guard JSON 전체를 읽은 사실과 조립 사용을 구분합니다. 공식 최종6 registry 미확인입니다.

## 3. 방법과 비교 대상

1170D=기존18D+정규화 Mobile576D+abs(e[i]-e[i-1])576D. 선형1171파라미터, 같은 targets·학습행·native i-4..i+3 지원입니다. 학습행만의 mean/std와 clip[-10,10]을 사용합니다. 같은 per-coordinate L2를 유지하려고 penalty=lambda*sum(w²)/18로 고정했으며 고차원 mean으로 약화하지 않았습니다. 새 encoder나 decode는 없습니다.

고정 Mobile예측을 전부 남기고 모든 기존예측에서3초초과한 peak/NMS3만 더합니다. 비교·선택 기준은 이전18D 결합 검증 P58.0524/R26.6781/F36.5566%입니다. 기존 운영 기준선은 계속 frozen Mobile입니다.

## 4. 측정 방법

코드·protocol을fit전에커밋/원격확인했습니다. 3L2(.001/.01/.1)×600 Adam lr.03 fullbatch·zeroinit·seed200, 모델당120초상한과5threshold(.2/.35/.5/.65/.8)를 고정했습니다. 같은 common i-11..i+8지원·전체 참조 FN 분모·±1/3/5초 최대개수 일대일 매칭입니다.

검증19에서 이전18D 결합 이상 P/R+엄격 F1증가가 필수입니다. F1/FP/추가수/L2/threshold 순으로 동률을 처리합니다. 없으면1170D선택없음, train/all125 새선택성능은 계산하지 않습니다. 이3가족만 누적45정책(30+15)이며 검증 반복 노출입니다.

## 5. 결과

사전 조건0/15, selected:null. 새 정책이나 운영교체는 없습니다.

| L2 | threshold | 추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
'''
for x in table:
 q=x['micro']['3'];body+=f"| {x['lambda']} | {x['threshold']} | {x['added']} | {q['tp']} | {q['fp']} | {q['fn']} | {q['precision']*100:.2f}% | {q['recall']*100:.2f}% | {q['f1']*100:.2f}% | 불충족 | 1회·validation19 |\n"
body+=f'''
관찰 최고 F1(선택 아님)은 λ{best['lambda']}/threshold{best['threshold']}의 TP{m['tp']}/FP{m['fp']}/FN{m['fn']}, P{m['precision']*100:.2f}/R{m['recall']*100:.2f}/F{m['f1']*100:.2f}%입니다. 이전18D결합155/112/426 대비 TP+24/FP+94이며 정밀도58.05→46.49%로 낮아졌습니다. 최고 F1을 이유로 사전 P/R조건을 완화하지 않았습니다.

실제 optimizer3개 총{sum(x['fit_s'] for x in training):.4f}초는 학습 루프만의 CUDA동기화 wall time이며 전체실행시간이 아닙니다. peak Torch allocated 최대{max(x['peak_torch_allocated_bytes'] for x in training)}B, 새decode/encoder/유료0입니다.

## 6. 무엇을 놓쳤나 (사례)

이1170D회차는 선택이 없으므로 새 all125선택예측이나 사후 시각사례를 만들지 않았습니다. [앞선18D 사례관찰](visual_union_report.html)은 train-only·9프레임/사례이며 이번 실패의 원인 판정으로 재사용하지 않습니다. 고차원 과적합·AI참조오류·시각의미모호성 중 어떤 원인이 주도했는지는 미확인입니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 더 큰 모델이나 threshold확대 전에 고정후보의 국소 시간적 지속성을 별도 가설로 점검할 수 있습니다. 아직 실행·선택하지 않았고 개선을 보장하지 않습니다. 이번1170D회차의 조건을 사후 수정하지 않습니다. 이전18D 개발결합도 전체125 정밀도가 감소한 교환이므로 운영 미채택입니다.

## 8. 한계

같은 검증19를 반복 사용했으며 독립평가가 아닙니다. 45는 세후속가족의 정책수만 뜻합니다. encoder고정·loss행고정·규칙고정 아래1170D3모델의 조건실패이며 모든 영상표현이나 정규화 가설의 실패를 뜻하지 않습니다. 의미 정답·다른 주방 일반화·통계 유의성은 주장하지 않습니다.

## 9. 재현과 산출물

full_mobile_union.py, full_mobile_union_freeze.json, runs/full_mobile_union_v1의 protocol·execution_origin·입력해시·정규화·학습영수증·모델·score·15검증예측·selection_freeze·빈선택결과를 보존합니다. verify_full_mobile_union.py는 full특성125해시·신규채널375대조·마스크250·target125·정규화3·CPUscore375(maxerror1.61e-6)·Hungarian855행을 독립 검산했습니다. 선택실패에 따라 all125선택검산은0입니다.

## 10. 결론과 남은 일

조건실패와 검산 완료를 기록했습니다. 연구는 계속 진행 중이며 Task200을 완료하거나 MR로 자동종료하지 않습니다. 운영 정책은 교체하지 않습니다.

## 정정 이력

2026-10-26 최초보고. 배정106/77과 실제loss88/71을 구분하고 관찰 최고F1을 선택결과로 표시하지 않습니다. 이전 raw run과 human review flags 불변입니다.
'''
(H/'full_mobile_union_report.md').write_text((header+body).replace('abs(e[i]-e[i-1])','abs(현재 e−직전 e)').replace('clip[-10,10]','−10~10으로 clip'),encoding='utf-8')
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'full_mobile_union_verified','state':'PUBLISHING','run_id':'full_mobile_union_v1','current_action':'1170D가설0/15조건실패·독립검산완료,실패보존·MR동기화','progress':{'completed':15,'total':15,'unit':'사전정책'},'latest_result':{'selected':None,'feasible':0,'new_policy_count':15,'three_family_policy_count':45,'paid_calls':0},'evidence_paths':['full_mobile_union_report.html','runs/full_mobile_union_verification_v1/verification.json'],'next_action':'보고서/코드따라읽기/MR정확readback후다음독립가설','limitations':['미검수AI참조','반복개발검증19','운영교체0']})
print('FULL_MOBILE_REPORT_READY_FAILED0of15')
