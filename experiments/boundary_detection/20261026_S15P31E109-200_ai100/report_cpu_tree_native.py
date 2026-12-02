"""CPU execution evidence and failed quality gate are different conclusions."""
from pathlib import Path
from datetime import datetime,timezone
import json
H=Path(__file__).resolve().parent;P=H/'runs/cpu_tree_native_union_v1'
def read(p):return json.loads(p.read_text('utf-8'))
def put(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert read(H/'runs/cpu_tree_native_verification_v1/verification.json')['status']=='PASS';table=read(P/'validation_candidates.json');assert not any(x['feasible'] for x in table);training=read(P/'training_receipts.json');completion=read(P/'completion.json')
header=(H/'native_extension_union_report.md').read_text('utf-8').split('![지원확대')[0]
header=header.replace('# 공통 지원 밖의 짧은 문맥 후보를 더하면 얼마나 회복되는가','# GPU 없이 고정 특성으로 학습한 비선형 모델이 더 나은가').replace('지원확대 회차 검산 완료·개발자료 조건부 회복','CPU학습실증·품질조건0/15실패').replace('기존common예측 보존+common밖native유효후보 추가로 경계를 회복하는가','같은native지원·같은18D행에서CPU비선형모델이선형부모를넘는가').replace('부모18D common예측 + 기존18D3모델의native밖이아닌common밖후보','CPU histogram gradient boosted regressor3개·가중MSE').replace('기존1Hz score만·3score×5threshold=15설정·새학습0','기존18D cache·3모델×200트리·threshold5개=15설정').replace('부모18D common union·지원확대; common상한50.84/native상한96.03%','선형native확대정책·동일지원·native상한96.03%').replace('부모18D common union·refs5008고정·마스크범위확대·같은3초매칭','선형native확대·동일지원/참조/3초매칭').replace('평가 전55c1422dc10a012c8722e524f03641f2cdcd8e9c · active freeze_v2 · source blob일치','fit 전cb6089162a60602fa6ad147e054e1faa8d7b5251 · cpu_tree_native_union_freeze.json').replace('새학습/미디어decode/다운로드/API/paid/서버변경0','CPU학습3개·GPU초기화/encoder/decode/API/paid/환경변경0')
svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 190" font-family="Pretendard,sans-serif"><title>고정 특성의 CPU 학습과 품질 검증</title><desc>기존18차원특성으로CPU모델을학습하고같은native지원에서검증하되실행가능성과품질조건실패를분리한다.</desc>']
for k,(a,b) in enumerate([('기존18D cache 재사용','새 encoder / decode 0'),('CPU 모델3개 학습','같은38374행 · 200트리'),('검증19 · 15설정','같은native지원 · P/R 조건'),('CPU 실행 가능 · 조건 실패','GPU초기화0 · 운영미채택')],1):
 x=10+(k-1)*280;svg.append(f'<g data-step="{k}" data-label="{a}"><rect x="{x}" y="30" width="250" height="110" rx="8" fill="white" stroke="#8050b9"/><text x="{x+125}" y="72" text-anchor="middle" font-size="18">{a}</text><text x="{x+125}" y="108" text-anchor="middle" font-size="15">{b}</text></g>')
svg.append('</svg>');(H/'figures/cpu_tree_flow.svg').write_text(''.join(svg),encoding='utf-8')
body='''![고정특성 CPU학습과 검증](figures/cpu_tree_flow.svg)

**그림 1.** 인코더특성추출과후속CPU학습을분리했습니다. CPU실행이확인돼도품질개선조건을통과한것은아닙니다.

## 요약

**쉽게 말하면:** 이미추출한특성을쓰면GPU없이도작은비선형모델을학습하고전체개발클립의점수를계산할수있었습니다. 하지만검증정밀도·재현율유지조건은15설정모두실패해새모델은선택하지않았습니다. CPU실행가능성과모델품질을별도로보고합니다.

## 1. 질문과 범위

같은18D특성·native학습행에서비선형CPU모델이선형부모보다후보를잘구분하는지새run으로시험했습니다. 기존CUDA선형wrapper의CPU지원이완성됐다는뜻이아닙니다. 새sklearnCPU모델경로를추가했습니다. AWS/Runpod업로드나클라우드실행은하지않았습니다.

## 2. 정답 자료

사용자명시승인AI100의사라벨학습·검증,AI출처와reviewed:false불변입니다. 배정train106클립77원본,실제native학습88클립71원본38374행·targetmass3207,검증19/19원본581참조입니다. 과거4 feature/target/score/fit/선택/평가제외·공용guard전체읽기와구분·공식최종6미확인입니다.

## 3. 방법과 비교 대상

HistGradientBoostingRegressor의weighted squared_error와출력0~1clip을사용했습니다. 보정확률이아니고모델계열과BCE→MSE손실이함께바뀐가족입니다. 트리의bin은train행만fit하고정규화는없습니다. 표본가중치는1+(min(20,(N−sum(y))/sum(y))−1)×y입니다. 타깃은기존1초삼각AI참조그대로입니다.

leaf7/15/31·각200트리·lr.05·minleaf64·L2=1·maxbins255·early_stopping=False·warmstart20트리chunk·seed200,CPUthreadpool4를사전고정했습니다. 기존common예측은보호하고같은native지원의common밖에tree peak/NMS3를추가하므로이전linear native추가부분을교체하는비교입니다. 지원범위는확대하지않았습니다. 공식API와설정은 [scikit-learn1.9.1 문서](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html)를확인했습니다.

## 4. 측정 방법

source/protocol을fit전에원격고정했습니다. CPU4threads·모델45초softbudget을20트리chunk사이에검사하므로최대1chunk초과가능성을명시했습니다. 3모델×threshold.2/.35/.5/.65/.8=15설정만검증19에서선택합니다. 이전linear native P58.3682/R48.0207/F52.6912%이상P/R+엄격F증가가필수이며F/FP/추가수/적은leaf/높은threshold순동률처리합니다. 같은native지원·point-valid참조전체FN분모·±1/3/5초일대일최대개수매칭입니다.

## 5. 결과

품질조건0/15,selected:null. 새all125선택성능은계산하지않았습니다. 관찰최고(선택아님)는leaf7/.5의349TP305FP232FN P53.36/R60.07/F56.52%입니다. 부모279TP199FP302FN대비TP+70/FP+106,정밀도58.37→53.36%감소로실패했습니다. F1만높다고사후선택하지않습니다.

| leaf | threshold | 검증추가 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 사전조건 | 반복 수 · 범위 |
|---|---|---:|---:|---:|---:|---|---|---|---|---|
'''
for x in table:
 m=x['micro']['3'];body+=f"| {x['max_leaf_nodes']} | {x['threshold']} | {x['added']} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']*100:.2f}% | {m['recall']*100:.2f}% | {m['f1']*100:.2f}% | 불충족 | 1회·validation19 |\n"
body+='''
| CPU모델 | 트리 | fit wall초 | fit process CPU초 | cached125clip score초 | 모델bytes |
|---|---:|---:|---:|---:|---:|
'''
for x in training:body+=f"| leaf{x['max_leaf_nodes']} | {x['iterations']} | {x['fit_wall_s']:.3f} | {x['fit_process_cpu_s']:.3f} | {x['score_125clips_wall_s']:.3f} | {x['model_bytes']} |\n"
body+=f'''
fit wall합{sum(x['fit_wall_s'] for x in training):.3f}초,실행본문wall{completion['wall_s']:.3f}초입니다. GPU초기화false·새encoder/decode0입니다. fit시간은직렬화/후속score를제외하고processCPU는여러thread때문에wall보다클수있습니다. score시간은이미메모리에있는모델의predict/clip/cast이며모델로드·encoder·NPZ저장은제외합니다. 실행본문wall도Python시작/import·초기SHA검사이후의범위입니다. 원래검산receipt의CPU_reload_predict시간이름은넓게붙었지만실제timer는joblib.load뒤에시작하며scoreNPZ읽기/재생/비교시간입니다. cpu_tree_timing_scope_addendum.json에정확한측정범위를명시했습니다.

## 6. 무엇을 놓쳤나 (사례)

검증의높은재현율과많은추가FP가함께늘었습니다. 이번은선택이없어사후all125평가나새시각사례를추가하지않았습니다. 비선형성·가중MSE·score보정중어떤원인이정밀도감소를주도했는지는분리검증하지않았습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: CPU후속실험을공유하려면129NPZ manifest/SHA/fingerprint·모델/score·분할/guard·소스/의존성을함께묶습니다. 인코더가없는서버에서도같은cache후속학습/재생/평가는가능하나클라우드운영자원·공유저장소배포는별도입니다. clip/crop/keep/PTS/fps/전처리/encoder·weights변경이나cache누락은해당clip×encoder재추출이필요합니다. label/threshold만변경되면시각cache재사용가능하되target/guard/선택계보는재검산해야합니다.

## 8. 한계

칠가족105설정평가는중복제거없는계획설정횟수·동일개발검증19반복입니다. 고유정책수/프로젝트전체탐색수/독립최종평가아닙니다. CPU시간은이로컬기계·해당cache·모델만의실측이며모든모델/AWS서버성능이나GPU인코더추출속도벤치마크가아닙니다. 사용자보고AI신뢰도를새로수치검증했다고주장하지않습니다. 사람GT/운영교체없음입니다.

## 9. 재현과 산출물

cpu_tree_native_union.py, cpu_tree_native_union_freeze.json, runs/cpu_tree_native_union_v1의환경/학습chunk시간/모델joblib/score/15검증예측/선택없음/빈결과를보존합니다. verify_cpu_tree_native.py는mask375·train행/target·모델3개설정/200트리·CPUreload375클립score오차0·Hungarian855·GPU초기화false를독립검산했습니다. 실제측정환경은PythonCPUtorch·sklearn1.9.1이며environment.json에버전/해당threadpool을보존했습니다.

## 10. 결론과 남은 일

고정특성으로CPU학습과score재생을할수있음을실증했고품질조건실패도보존했습니다. 부모linear native연구정책과운영Mobile을유지합니다. Task200은진행중입니다.

## 정정 이력

2026-10-26최초보고. 기존GPU선형wrapper·인코더추출·CPU신규treefit·모델재생·매칭평가를구분했습니다. 검산timing이름과실제timer범위차이는별도addendum으로보완하고원본영수증불변입니다.
'''
(H/'cpu_tree_native_union_report.md').write_text(header+body,encoding='utf-8')
put(H/'cpu_tree_native_handoff.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'CPU_FIT_PROVEN_QUALITY_FAILED_RESEARCH_CONTINUES','source_commit':'cb6089162a60602fa6ad147e054e1faa8d7b5251','selected':None,'feasible':0,'seven_family_config_evaluations':105,'CPU_training':True,'GPU_initialized':False,'fit_wall_sum_s':sum(x['fit_wall_s'] for x in training),'fit_rows':38374,'CPU_model_reload_score_clips':375,'CPU_reload_score_error':0,'historical4_optimized':False,'human_flags_changed':False,'paid_calls':0,'operational_adoption':False,'next_hypothesis':'Complementarity of frozen CPUtree scores with preserved priorlinear native predictions; separate finite question,not yet frozen/run'})
put(H/'live_status.json',{'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'cpu_tree_verified','state':'PUBLISHING','run_id':'cpu_tree_native_union_v1','current_action':'CPU학습실증·품질0/15실패·재생375오차0·실패보존','progress':{'completed':15,'total':15,'unit':'사전설정'},'latest_result':{'selected':None,'feasible':0,'seven_family_config_evaluations':105,'GPU_initialized':False,'CPU_training':True,'paid_calls':0},'evidence_paths':['cpu_tree_native_union_report.html','runs/cpu_tree_native_verification_v1/verification.json'],'next_action':'MR본문/readback고정후CPUscore상호보완가설별도설계','limitations':['AI의사라벨학습','반복개발검증19','loss/모델함께변경','운영교체0']})
print('CPU_TREE_REPORT_READY_FITPROVEN_QUALITYFAILED')
