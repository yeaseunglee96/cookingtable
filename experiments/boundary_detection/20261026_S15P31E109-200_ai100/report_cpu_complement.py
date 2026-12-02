"""Report conditional complementarity and its fixed-policy fragility together."""
from pathlib import Path
from datetime import datetime,timezone
import json
H=Path(__file__).resolve().parent;P=H/'runs/cpu_tree_complement_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/cpu_tree_complement_verification_v1/verification.json')['status']=='PASS';table=read(P/'validation_candidates.json');account=read(H/'runs/cpu_tree_complement_accounting_v1/summary.json');before=read(H/'runs/native_extension_union_v1/results.json');after=read(P/'results.json')
header=(H/'native_extension_union_report.md').read_text('utf-8').split('![지원확대')[0]
header=header.replace('# 공통 지원 밖의 짧은 문맥 후보를 더하면 얼마나 회복되는가','# 기존 선형 예측을 지킨 CPU 점수 결합의 선택은 얼마나 안정적인가').replace('지원확대 회차 검산 완료·개발자료 조건부 회복','CPUscore결합 검산완료·조건부선택취약성기록').replace('기존common예측 보존+common밖native유효후보 추가로 경계를 회복하는가','선형native예측보존+기존CPUscore추가의조건부선택과취약성은어떤가').replace('부모18D common예측 + 기존18D3모델의native밖이아닌common밖후보','선형native예측전부+고정CPUtree3score·새fit/predict0').replace('기존1Hz score만·3score×5threshold=15설정·새학습0','기존CPUscore3개×threshold5개=15설정·새fit/predict0').replace('부모18D common union·지원확대; common상한50.84/native상한96.03%','선형native확대·동일native지원·상한96.03%').replace('부모18D common union·refs5008고정·마스크범위확대·같은3초매칭','선형native확대·동일지원/참조/3초매칭').replace('평가 전55c1422dc10a012c8722e524f03641f2cdcd8e9c · active freeze_v2 · source blob일치','평가 전b287ee9046ed734d9253614ad9f773e207c7c0fb · cpu_tree_complement_freeze.json')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 190" font-family="Pretendard,sans-serif"><title>고정CPU점수의조건부결합과취약성</title><desc>선형native예측을전부보존하고기존tree점수만결합한다. 검증조건을통과해도작은정밀도차이와고정정책민감도를함께보고한다.</desc>']
for k,(a,b) in enumerate([('선형native 예측 보호','원예측 삭제/재가중 0'),('기존CPU tree score만','같은지원 · 새 fit/predict 0'),('검증15설정 중1개 통과','leaf15 / threshold.8'),('선택취약성 함께 보고','P차이0.0156%p · 운영미채택')],1):
 x=10+(k-1)*280;svg.append(f'<g data-step="{k}" data-label="{a}"><rect x="{x}" y="30" width="250" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{x+125}" y="72" text-anchor="middle" font-size="17">{a}</text><text x="{x+125}" y="108" text-anchor="middle" font-size="14">{b}</text></g>')
svg.append('</svg>');(H/'figures/cpu_complement_flow.svg').write_text(''.join(svg),encoding='utf-8')
body='''![고정CPU점수결합과취약성](figures/cpu_complement_flow.svg)

**그림 1.** 검증조건통과를그대로기록하면서매우작은정밀도여유와원본구성민감도도함께보고합니다. 운영교체는없습니다.

## 요약

**쉽게 말하면:** 새CPU모델로기존추가후보를교체하는것은실패했지만,기존예측을지키고멀리떨어진후보만더하자검증조건1개가통과했습니다. 다만정밀도여유는약0.016%p이고원본하나를제외하면19번중7번조건을유지하지못했습니다. 조건부개발선택이며안정적인일반화성과로부르지않습니다.

## 1. 질문과 범위

앞선CPUtree교체0/15를보존하고새결합질문으로분리했습니다. 현재선형native예측(common+기존1818추가)을전부보호합니다. 같은native에서common밖tree peak/NMS3중모든보호예측에서3초초과한후보만추가합니다. 새fit·모델predict·encoder·decode는없습니다.

## 2. 정답 자료

사용자명시승인AI100의사라벨탐색,AI출처/reviewed:false불변·사람GT아닙니다. 초기125클립96원본5008참조,선택검증19/19원본581참조입니다. 과거4특성/target/score/선택/평가제외·공용guard전체읽기와구분·공식최종6미확인입니다.

## 3. 방법과 비교 대상

고정CPUtree leaf7/15/31 score와threshold.2/.35/.5/.65/.8의15설정입니다. 이전treefit의가중MSE·AI의사라벨계보를그대로상속합니다. 보호예측삭제/재가중·새지원/새모델추론없습니다. 같은native지원이므로이번차이는지원확대자체의새효과가아닙니다.

## 4. 측정 방법

소스/protocol을평가전원격고정했습니다. 검증19에서부모P58.3682/R48.0207/F52.6912%이상P/R+엄격F상승, F/FP/추가수/적은leaf/높은threshold순동률처리입니다. 선택freeze후만train/all125를기술적으로집계했습니다. ±1/3/5초일대일최대개수매칭·참조전체FN분모불변입니다.

여덟가족120설정평가(각15)는중복제거없는계획설정횟수이며같은검증19반복노출입니다. 고유정책수·프로젝트전체탐색수·독립평가로부르지않습니다.

## 5. 결과

1/15조건통과,leaf15/threshold.8선택입니다. 검증정밀도58.3682→58.3838%의여유는0.0156375%p입니다. 전체125정밀도는64.3606→64.3021%로약0.0585%p감소했습니다. 이교환과작은선택여유를생략하지않습니다.

| 분할 · 방법 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 |
|---|---:|---:|---:|---|---|---|
'''
for scope in ('validation','train','all_development'):
 for label,source in [('선형native',before),('CPUscore결합',after)]:
  m=source[scope]['micro']['3'];body+=f"| {scope} · {label} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.4f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% |\n"
body+='''
| leaf | threshold | 검증추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
'''
for x in table:
 m=x['micro']['3'];body+=f"| {x['max_leaf_nodes']} | {x['threshold']} | {x['added']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.4f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | {'충족' if x['feasible'] else '불충족'} | 1회·validation19 |\n"
body+='''
## 6. 무엇을 놓쳤나 (사례)

정확한회계는전체추가117개중75매칭/42미매칭,기존예측2개매칭변경으로순TP+73/FP+44입니다. 검증추가17개는10매칭/7미매칭·순TP+10/FP+7입니다. 새로매칭된참조73개,기존참조매칭손실0입니다. 개별추가후보와순TP를구분하고사람의미정답으로해석하지않습니다.

선택후같은고정정책에서검증원본을하나씩제외하는기술적민감도를계산했습니다. 19번중12번만같은P/R/F조건을유지하고7번은실패했습니다. 정밀도차이는−0.1888~+0.2138%p입니다. 이는새독립fold/재학습/재선택/유의성검정이아닙니다. 가상으로FP1개를추가하면289TP207FP292FN·P58.2661%로부모P조건을못넘습니다. 실제라벨/예측을바꾼것이아닌산술스트레스시나리오입니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 같은검증19의추가그리드를계속늘리기보다train원본내부의고정분할선택과선택후고정정책민감도를구분하는연구절차를정리합니다. 이미발생한검증노출이사라지는것은아닙니다. 현재선택을취소하거나사후조건을완화하지않고원시선택과취약성을함께보존합니다. 운영교체는별도이며실행하지않습니다.

## 8. 한계

반복개발검증·미세한P여유·원본구성민감도·전체125정밀도감소입니다. F1상승을안정적일반화나독립최종성능으로부르지않습니다. 사용자보고AI신뢰도를새수치검증했다고주장하지않고사람GT로재분류하지않습니다. 같은모델score재사용의상호보완성만시험했으며새CPU학습효율을측정한회차도아닙니다.

## 9. 재현과 산출물

cpu_tree_complement.py/freeze, runs/cpu_tree_complement_v1의입력지원/15검증예측/selectionfreeze/전체개발결과를보존합니다. 독립mask375·Hungarian검증855/선택375·부모예측보존/거리/추가117PASS입니다. diagnose_cpu_complement.py와accountingrun에개별매칭회계/원본LOO/가상FP스트레스·rawSHA를보존합니다. 새fit/predict/encoder/decode/유료/환경변경0입니다.

## 10. 결론과 남은 일

조건부개발선택과취약성분석을완료했습니다. 운영Mobile은유지합니다. 다음연구는선택절차/고정정책해석을분리하고Task200은계속진행중입니다.

## 정정 이력

2026-10-26최초보고. 조건통과와취약성을동시에명시하고원본제외민감도를독립CV로부르지않았습니다. FP1가상시나리오는실제결과변경과구분하며raw/AI검수상태불변입니다.
'''
(H/'cpu_tree_complement_report.md').write_text(header+body,encoding='utf-8')
put(H/'cpu_tree_complement_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'CONDITIONAL_DEVELOPMENT_SELECTION_FRAGILE_NO_OPERATIONAL_ADOPTION','source_commit':'b287ee9046ed734d9253614ad9f773e207c7c0fb','selected':{'max_leaf_nodes':15,'threshold':.8},'feasible':1,'eight_family_config_evaluations':120,'validation':after['validation']['micro']['3'],'all_development':after['all_development']['micro']['3'],'validation_precision_margin_pp':account['validation_precision_margin_pp'],'fixed_policy_leave_one_original_out_pass':12,'fixed_policy_leave_one_original_out_fail':7,'new_fit':False,'new_model_predict':False,'historical4_optimized':False,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False,'next_action':'Document train-internal selection protocol and frozen-policy sensitivities before expanding repeated-validation grids'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'cpu_complement_verified','state':'PUBLISHING','run_id':'cpu_tree_complement_v1','current_action':'CPUscore결합1/15조건부선택·P여유0.0156%p/LOO7실패취약성동시보존','progress':{'completed':15,'total':15,'unit':'사전설정'},'latest_result':{'selected':{'max_leaf_nodes':15,'threshold':.8},'feasible':1,'eight_family_config_evaluations':120,'fixed_policy_LOO_fail':7,'new_fit':False,'paid_calls':0},'evidence_paths':['cpu_tree_complement_report.html','runs/cpu_tree_complement_accounting_v1/summary.json'],'next_action':'MR본문/readback후train내부선택프로토콜과고정정책민감도분리','limitations':['AI의사라벨탐색','반복개발검증19','미세P여유/전체P소폭감소','운영교체0']})
print('CPU_COMPLEMENT_REPORT_READY_CONDITIONAL_FRAGILE')
