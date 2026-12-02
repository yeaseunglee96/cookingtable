# GPU 없이 고정 특성으로 학습한 비선형 모델이 더 나은가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · CPU학습실증·품질조건0/15실패·운영 미채택 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 후속 |
| 질문 | 같은native지원·같은18D행에서CPU비선형모델이선형부모를넘는가 |
| 대상 | 초기125클립/96원본; 선택19/19원본·학습106은 기술적 보고만·과거4 제외 |
| 정답 성격 | 사용승인AI100기준·AI생성/reviewed:false보존·출처/상태는품질등급·자동가중아님 |
| 평가 층 | 경계 후보 위치·AI 참조 일치도 |
| 판독 주체 | CPU histogram gradient boosted regressor3개·가중MSE |
| 매칭 · 허용 오차 | 최대개수 일대일 ±1·3·5초; 선택 ±3초 |
| 예산 | 기존18D cache·3모델×200트리·threshold5개=15설정 |
| 기준선 · 상한 | 선형native확대정책·동일지원·native상한96.03% |
| 비교 기준 | 선형native확대·동일지원/참조/3초매칭 |
| 개발 · 평가 분할 | 검증19만선택·동일19반복노출; 독립평가 아님; 과거4 최적화/평가 제외 |
| 코드 · 자료 | fit 전cb6089162a60602fa6ad147e054e1faa8d7b5251 · cpu_tree_native_union_freeze.json |
| 모델 · 비용 | CPU학습3개·GPU초기화/encoder/decode/API/paid/환경변경0 |

![고정특성 CPU학습과 검증](figures/cpu_tree_flow.svg)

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
| 7 | 0.2 | 561 | 367 | 461 | 214 | 44.32% | 63.17% | 52.09% | 불충족 | 1회·validation19 |
| 7 | 0.35 | 467 | 357 | 377 | 224 | 48.64% | 61.45% | 54.30% | 불충족 | 1회·validation19 |
| 7 | 0.5 | 387 | 349 | 305 | 232 | 53.36% | 60.07% | 56.52% | 불충족 | 1회·validation19 |
| 7 | 0.65 | 314 | 325 | 256 | 256 | 55.94% | 55.94% | 55.94% | 불충족 | 1회·validation19 |
| 7 | 0.8 | 112 | 212 | 167 | 369 | 55.94% | 36.49% | 44.17% | 불충족 | 1회·validation19 |
| 15 | 0.2 | 543 | 364 | 446 | 217 | 44.94% | 62.65% | 52.34% | 불충족 | 1회·validation19 |
| 15 | 0.35 | 460 | 353 | 374 | 228 | 48.56% | 60.76% | 53.98% | 불충족 | 1회·validation19 |
| 15 | 0.5 | 382 | 346 | 303 | 235 | 53.31% | 59.55% | 56.26% | 불충족 | 1회·validation19 |
| 15 | 0.65 | 302 | 322 | 247 | 259 | 56.59% | 55.42% | 56.00% | 불충족 | 1회·validation19 |
| 15 | 0.8 | 106 | 217 | 156 | 364 | 58.18% | 37.35% | 45.49% | 불충족 | 1회·validation19 |
| 31 | 0.2 | 527 | 356 | 438 | 225 | 44.84% | 61.27% | 51.78% | 불충족 | 1회·validation19 |
| 31 | 0.35 | 440 | 348 | 359 | 233 | 49.22% | 59.90% | 54.04% | 불충족 | 1회·validation19 |
| 31 | 0.5 | 366 | 337 | 296 | 244 | 53.24% | 58.00% | 55.52% | 불충족 | 1회·validation19 |
| 31 | 0.65 | 282 | 307 | 242 | 274 | 55.92% | 52.84% | 54.34% | 불충족 | 1회·validation19 |
| 31 | 0.8 | 83 | 207 | 143 | 374 | 59.14% | 35.63% | 44.47% | 불충족 | 1회·validation19 |

| CPU모델 | 트리 | fit wall초 | fit process CPU초 | cached125clip score초 | 모델bytes |
|---|---:|---:|---:|---:|---:|
| leaf7 | 200 | 12.388 | 21.938 | 0.232 | 74679 |
| leaf15 | 200 | 12.302 | 20.906 | 0.252 | 153852 |
| leaf31 | 200 | 12.771 | 22.531 | 0.352 | 311227 |

fit wall합37.461초,실행본문wall39.718초입니다. GPU초기화false·새encoder/decode0입니다. fit시간은직렬화/후속score를제외하고processCPU는여러thread때문에wall보다클수있습니다. score시간은이미메모리에있는모델의predict/clip/cast이며모델로드·encoder·NPZ저장은제외합니다. 실행본문wall도Python시작/import·초기SHA검사이후의범위입니다. 원래검산receipt의CPU_reload_predict시간이름은넓게붙었지만실제timer는joblib.load뒤에시작하며scoreNPZ읽기/재생/비교시간입니다. cpu_tree_timing_scope_addendum.json에정확한측정범위를명시했습니다.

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


### 라벨 출처·검수 상태와 품질 판단의 구분

사용자 정정에 따라 human_reviewed/ai_generated는 출처·상태이고 품질 등급이나 자동 학습 가중치가 아닙니다. 기존16개도 기준 일관성을 별도로 확인해야 하며 자동 상위·유일정답으로 두지 않습니다. AI100 사용승인과 flags·기존분할·사전가중치는 유지합니다. 현재 positive/sampleweight는 train target 불균형에서 계산한 값이며 사람/AI 검수여부 가중이 아닙니다. label_provenance_not_quality_addendum.json에 기록했고 기준·버전·일관성·실측으로 판단합니다.


### 감독 문맥 지원과 실제 영상 입력의 구분

common/native는 이 벤치마크가 요구한 보수적인 감독 문맥 유효 범위입니다. common밖native26820표본의 long-context실패 사유에는 coverage/closedunknown26012개가 포함되며 clip문맥부족808·invalid차분100과 겹칠 수 있습니다. 주로 라벨 seam 등 감독 문맥 규칙과 관련된 것이며 실제 영상/embedding 부재나 TCN의 수치 추론 불가능을 뜻하지 않습니다. 동일native의 frozenMobile비교가 불가하다는 설명도 같은엄격guard의 유효출력이라는 조건입니다. padding/guard완화는 다른정책이고 production전체영상 능력을 독립입증한 것이 아닙니다.

이미 저장된 frozen_compare_v2의 historical_point_sensitivity Mobile은 전체125 P59.35/R72.36/F65.22%,검증19 P53.05/R70.40/F60.50%입니다. point mask는 full-contextguard를 보장하지 않는 다른유효성조건이므로 primary strict/native와 섞어 우열을단정하지않습니다. 새선택/실험이 아닌 기존민감도입니다. native지원확대F55.67%를 모든조건에서 최고F라고 부르지않고,참조/지원조건별P/R교환과 함께 해석합니다. 원래 mask·raw예측·분할·학습가중치·라벨은 바꾸지 않았습니다.
