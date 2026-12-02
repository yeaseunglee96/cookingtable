"""Report support-expansion effects explicitly, keeping all prior strata frozen."""
from pathlib import Path
from datetime import datetime,timezone
import json
H=Path(__file__).resolve().parent;P=H/'runs/native_extension_union_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/native_extension_union_verification_v1/verification.json')['status']=='PASS';table=read(P/'validation_candidates.json');selection=read(P/'selection_freeze.json')['selected'];assert selection['lambda']==.001 and selection['threshold']==.65
old=(H/'linear_union_report.md').read_text('utf-8');header=old.split('![고정 예측')[0]
header=header.replace('# 학습score는 기존 Mobile 예측을 보존할 때 도움이 되는가','# 공통 지원 밖의 짧은 문맥 후보를 더하면 얼마나 회복되는가').replace('유한 결합회차 검증 완료·개발 tradeoff·운영 미채택','지원확대 회차 검산 완료·개발자료 조건부 회복·운영 미채택').replace('단독18D가 실패했어도 고정 Mobile에 먼 후보만 추가하면 상호 보완적인가','기존common예측 보존+common밖native유효후보 추가로 경계를 회복하는가').replace('고정 Mobile 예측 + 이미 학습된18D3모델 score; 이번 optimizer/encoder 실행0','부모18D common예측 + 기존18D3모델의native밖이아닌common밖후보').replace('기존1Hz=분당60장 cache·추가 프레임판독0·3score×5threshold=15조합','기존1Hz score만·3score×5threshold=15설정·새학습0').replace('frozen Mobile·동일common지원; 초기125 완화3초관측상한50.84%','부모18D common union·지원확대; common상한50.84/native상한96.03%').replace('초기125 고정 Mobile·같은 refs5008·같은 마스크·같은3초 매칭','부모18D common union·refs5008고정·마스크범위확대·같은3초매칭').replace('실행 전 source b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039 · linear_union_freeze.json · 실행시blob일치assert','평가 전55c1422dc10a012c8722e524f03641f2cdcd8e9c · active freeze_v2 · source blob일치')
body='''![지원확대와 효과분리](figures/native_extension_flow.svg)

**그림 1.** 기존 common예측을 전부 보존하고 native안의 common밖 후보만 추가합니다. 지원 확대 효과를 포함하므로 같은지원의 분류기 개선으로 설명하지 않습니다.

## 요약

**쉽게 말하면:** 긴 공통 문맥이 없어 후보를 낼 수 없던 시간대에 짧은 문맥 모델의 후보를 더하자 AI참조와 맞는 경계를 많이 회복했습니다. 하지만 관측 범위 자체가 넓어졌고 반복 사용한 개발검증의 결과이므로, 분류기 자체의 일반화 성과나 운영 채택으로 부르지 않습니다.

- 검증19 사전15설정 중6개 조건통과, λ.001/threshold.65선택입니다.
- 검증19 부모155/112/426(P58.05/R26.68/F36.56%)→확대279/199/302(P58.37/R48.02/F52.69%)입니다.
- 전체125 부모1260/738/3748(P63.06/R25.16/F35.97%)→확대2456/1360/2552(P64.36/R49.04/F55.67%)입니다.
- 제안: 개발 단계의 지원 병목 회복 근거로 보존합니다. 사람 정답·독립평가·운영 배포 검증은 완료하지 않았습니다.

## 1. 질문과 범위

단독18D·1170D·지속성gate의 실패를 보존했습니다. 이번은 후보를낼수있는지원범위가원인인지분리한 새질문입니다. 기존 common i-11..i+8예측은전부유지하고18D native i-4..i+3중common밖만추가했습니다. 새로운학습·encoder·decode는없습니다.

## 2. 정답 자료

D 미검수 AI 참조·reviewed:false 불변, 초기125클립96원본·point-valid5008참조입니다. 선택은검증19클립19원본581참조입니다. 과거4 feature/target/score/선택/평가제외,공용guardJSON전체읽기와구분합니다. 공식최종6 registry 미확인입니다. parent모델의배정학습106/77과실제loss88/71·38374행은변경없습니다.

## 3. 방법과 비교 대상

부모는선택된18D common union으로원Mobile예측도포함합니다. 3개기존18D score 각각native전체에서peak/NMS3한뒤common센터를버리고모든부모예측에서3초초과한것만추가했습니다. 삭제·재가중·새위치수정은없습니다. 지원외확장은known/closedguard/유효raw지원검사를완화하지않습니다.

## 4. 측정 방법

3score×5threshold15설정만평가전고정했습니다. 검증19에서부모이상P/R+엄격F1상승을조건으로F1/FP/추가수/L2/threshold순동률처리,선택freeze후train/all125를기술적으로집계했습니다. ±1/3/5초일대일최대개수매칭·FN참조분모불변입니다.

다섯후속가족의계획설정평가는총75회(각15)입니다. 같은결과나정책의중복을제거한고유정책수는아니며프로젝트전체탐색수도아닙니다. 같은검증19반복노출로독립평가가아닙니다.

## 5. 결과

| 분할 · 방법 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 |
|---|---:|---:|---:|---|---|---|
'''
before=read(H/'runs/linear_union_v1/results.json');after=read(P/'results.json')
for scope in ('validation','train','all_development'):
 for label,source in [('부모common',before),('native추가',after)]:
  m=source[scope]['micro']['3'];body+=f"| {scope} · {label} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% |\n"
body+='''
| 지원 범위 · 전체125 | 유효 표본 | 전체67277대비 | 완화3초매칭상한 | 참조5008대비 |
|---|---:|---|---:|---|
| 이전 common | 17604 | 26.17% | 2546 | 50.84% |
| 확장후 native | 44424 | 66.03% | 4809 | 96.03% |
| native중common밖 | 26820 | 39.87% | 4461 | 89.08% |

완화상한은유효표본을모두내고peak/NMS를무시한기회상한이며모델성능이아닙니다. 각지원의같은참조가허용오차에서겹쳐매칭될수있으므로common과common밖상한을더하지않습니다. 확대효과와같은지원의분류기성능을분리합니다.

| L2 | threshold | 검증추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
'''
for x in table:
 m=x['micro']['3'];body+=f"| {x['lambda']} | {x['threshold']} | {x['added']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | {'충족' if x['feasible'] else '불충족'} | 1회·validation19 |\n"
body+='''
## 6. 무엇을 놓쳤나 (사례)

실제deterministic±3초회계는전체추가1818개중1217매칭/601미매칭,기존예측21개가매칭을잃어순TP+1196/FP+622입니다. 검증추가211개는124매칭/87미매칭으로순TP+124/FP+87입니다. 전체새로매칭한참조1196개·기존참조매칭손실0입니다. 원예측보존과원예측의매칭역할보존은다르므로개별추가후보와순TP를구분합니다.

train-only6매칭+6미매칭의결정적사례목록을원본당최대1개/범주로만들었습니다. 아직새사례프레임을관찰하지않았습니다. AI매칭이며의미GT·사람검수·모집단비율을뜻하지않습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 지원확대의새학습사례를실제프레임으로검토하고 common밖회복과미매칭을분리기록합니다. 별도운영조건·독립사람정답평가없이정책을교체하지않습니다. 이번설정은완료로동결하고threshold확대는하지않습니다.

## 8. 한계

큰F1차이에도지원범위가다르며기존같은지원125비교를대체하지않습니다. 같은개발검증반복·미검수AI참조·이미노출한모델score입니다. 통계유의성·독립최종평가·다른주방일반화·의미단계정답을주장하지않습니다. 더짧은문맥의지원은기회확대이면서국소맥락감소위험도포함합니다.

## 9. 재현과 산출물

native_extension_union.py, active native_extension_union_freeze_v2.json, runs/native_extension_union_v1과검산/회계run을보존합니다. 최초freeze직후정적검토에서없는match helper를기존match_boundaries/len으로교정했으며평가전수정입니다. 최초freeze와preflight addendum도보존했고정책·예산변경없음입니다.

독립검산: mask125클립/375해시·지원상한Hungarian750clip-mask·검증855행·선택125의375행·원예측보존·추가common밖·거리·선택조건PASS. 새학습/encoder/decode/유료/환경변경0입니다.

## 10. 결론과 남은 일

지원확대에서개발AI경계회복을확인했습니다. 운영미채택·Task200진행중입니다. 사례관찰과운영판단조건은남아있으며MR을종료지시로사용하지않습니다.

## 정정 이력

2026-10-26최초보고. common기준선/역사적4/독립최종평가와지원확대효과를분리했습니다. 누적75는중복제거없는설정평가횟수로명시했습니다. 최초preflight초안도보존했습니다.
'''
scope_note='''

### 입력 범위 보완 · 의사라벨 탐색 계보

앞선 short_linear_v1/1170D 학습은 reviewed:false AI target을 사용한 의사라벨 탐색입니다. 사람 검수 학습이 아닙니다. 현재 압축 대화에서 그 fit를 명시 승인한 사용자 원문을 검증하지 못해 추가 미검수AI label fit는 보류했습니다. 이번은 추가fit0이지만 재사용score의 같은 의사라벨 계보와 한계를 상속합니다. 원시 모델·실패·검수 상태를 보존하며 승인을 소급해서 만들지 않습니다. label_input_scope_addendum.json에 기록했습니다.

이후 사용자가 조율 세션을 통해 AI100의 미검수 상태가 의도적이며 그대로 학습·검증을 진행하라고 명시 승인했습니다. 일시 보류는 해제됐습니다. 사용자가 기존 신뢰도 검증과 모델 오차 수용을 알린 것이며 우리가 새 신뢰도 수치를 검증한 것은 아닙니다. ai100_explicit_fit_authorization_addendum.json에 현재 승인과 앞선 보류 이력을 구분했습니다. AI 출처와 reviewed:false는 유지하며 사람 정답으로 재분류하지 않습니다.
'''
body=body.replace('## 3. 방법과 비교 대상',scope_note+'\n## 3. 방법과 비교 대상')
body=body.replace('## 5. 결과','''동일native지원의 frozenMobile baseline을 엄격한 유효 문맥으로 새로 계산할 수는 없습니다. 실제 frozenTCN dilations1/2/4(반경7), 입력차분/그미분·Verifier의base-score미분·이웃peak를 합하면 i-11..i+8이 필요합니다. 단순mask완화는unknown/잘린문맥을혼입하고 padding/문맥절단은새정책이됩니다. 보수적으로유효한출력은기존common부분집합그대로여서새forward를하지않았습니다. 같은native에서동결Mobile의수치적추론이절대불가능하다는뜻이아니라같은guard조건의유효baseline이아니라는뜻입니다.

원본split은train77/val19/과거4이고OID교집합0입니다. train의coarse source는playlist-cooking-20261021, val은PLhDx3db4BL5DflM1T5tJun_XUg28pEXAz입니다. 서로다른기록명이독립주방·제작자·채널을보장하지않습니다. native hull과현재차분지원전체의known/closedunknown/clip경계/유효차분을검산했습니다. common밖26820표본중long clip문맥부족808, long invalid차분100, long coverage/closedunknown위반26012이며원인수는겹칠수있습니다. 기존30초seam/clip-edge unknown을줄이지않았습니다. crop/원본keep/offset은manifest기록을보존했으나full원본crop의미를독립재decode검수한것은아닙니다. runs/native_comparability_audit_v1에근거를보존했습니다.

## 5. 결과''')
(H/'native_extension_union_report.md').write_text(header+body,encoding='utf-8')
for name in ['short_linear_report.md','full_mobile_union_report.md','linear_union_report.md','temporal_gate_union_report.md','visual_union_report.md']:
 p=H/name;text=p.read_text('utf-8')
 marker='### 입력 범위 보완 · 의사라벨 탐색 계보'
 if marker in text:text=text.split(marker)[0].rstrip()
 p.write_text(text+scope_note,encoding='utf-8')
put(H/'native_extension_union_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'SUPPORT_EXPANSION_VERIFIED_RESEARCH_CONTINUES','source_commit':'55c1422dc10a012c8722e524f03641f2cdcd8e9c','selected':{'lambda':.001,'threshold':.65},'feasible':6,'new_config_evaluations':15,'five_family_config_evaluations':75,'not_deduplicated':True,'validation':after['validation']['micro']['3'],'all_development':after['all_development']['micro']['3'],'support_expansion_not_equal_support_model_gain':True,'operational_adoption':False,'historical4_optimized':False,'human_flags_changed':False,'paid_calls':0,'next_action':'Review deterministic train-only12cases with actual frames; preserve separate agent/human state'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'native_extension_verified','state':'PUBLISHING','run_id':'native_extension_union_v1','current_action':'지원확대6/15조건통과·독립검산완료·같은지원모델개선과구분','progress':{'completed':15,'total':15,'unit':'사전설정'},'latest_result':{'selected':{'lambda':.001,'threshold':.65},'validation_F1':after['validation']['micro']['3']['f1'],'all125_F1':after['all_development']['micro']['3']['f1'],'five_family_config_evaluations':75,'support_expansion':True,'paid_calls':0},'evidence_paths':['native_extension_union_report.html','runs/native_extension_union_verification_v1/verification.json','runs/native_extension_accounting_v1/summary.json'],'next_action':'MR본문동기화/정확readback후새train사례실제관찰','limitations':['미검수AI참조','반복개발검증19','지원범위변경효과포함','운영교체0']})
print('NATIVE_EXTENSION_REPORT_READY')
