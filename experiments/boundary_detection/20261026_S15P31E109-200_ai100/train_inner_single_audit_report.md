# 내부에서 고정한 후보 하나를 단일 audit하면 조건을 넘는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex · 2026-10-26 · 고정후보CPUrefit·단일audit검산완료·P조건실패 |
| Jira | S15P31E109-200 · 대표 Story -31 · Epic S15P31E109-1 · MR !96 후속 |
| 질문 | 내부고정λ.01/.5하나를전체train에refit하고기존연구정책P/R을넘는가 |
| 대상 | refittrain106/77·auditval19/19·전체125/96·참조5008/val581 |
| 정답 성격 | 사용승인AI100기준·AI생성/reviewed:false보존·출처/상태는품질등급·자동가중아님 |
| 평가 층 | 경계후보위치·AI100기준일치도·동결후보단일audit |
| 판독 주체 | train전체CPUrefit18D선형·기존보호예측혼합0 |
| 매칭 · 허용 오차 | 최대개수일대일±1·3·5초·단일audit3초 |
| 예산 | CPUrefit1모델×600steps·검증1threshold.5·재선택0 |
| 기준선 · 상한 | 현재CPUscore결합연구정책·동일native지원·전체상한96.03% |
| 비교 기준 | 동일val581/전체5008참조·같은native지원·파이프라인비교 |
| 개발 · 평가 분할 | 이전train내부OOF에서후보고정후전체trainrefit·기존노출val19단일audit |
| 코드 · 자료 | fit/audit전134875ce9e254980778656c77f1988e21fc649f8 · train_inner_single_audit_freeze.json |
| 모델 · 비용 | CPU4threads·1모델·GPU초기화/encoder/decode/API/paid/서버변경0 |

![내부후보 단일audit](figures/inner_single_audit_flow.svg)

**그림 1.** 내부OOF에서고정한후보하나만감사했습니다. 이미노출한검증19이고새독립최종평가가아닙니다.

## 요약

**쉽게 말하면:** 내부에서고른λ.01/임계값.5를그대로한번만평가했습니다. 검증F1과재현율은기준정책보다높았지만정밀도가낮아사전조건을못넘었습니다. 다른임계값을찾지않고실패를보존했습니다. CPUrefit과과거GPU의점수에는작은수치차이가있어도이번native.5예측집합은125클립모두같았습니다.

## 1. 질문과 범위

train내부OOF가고정한선형후보하나를train전체에CPUrefit하고기존검증19에서한정책만audit했습니다. 기존protected common/native예측을섞지않는순수18D모델입니다. 보호예측을결합한현재연구정책과의파이프라인비교이지순수구조ablation은아닙니다.

## 2. 정답 자료

사용승인AI100기준·AI출처/reviewed:false불변입니다. provenance/reviewstate는품질등급/자동학습가중이아니며기존16을자동상위/유일정답으로두지않습니다. 기준·버전·일관성·실측으로판단합니다. class positiveweight는train target불균형기준그대로입니다.

배정train106/77원본중실제native88/71·38374행·targetmass3207,검증19/19원본581참조,전체125/96원본5008참조입니다. train/val원본교집합0,과거4특성/target/score/fit/평가제외·공용metadata전체읽기와구분·공식최종6미확인입니다.

## 3. 방법과 비교 대상

CPUAdam600steps·lr.03·L2.01·zeroinit·seed200·18D/19파라미터,train-onlymean/std·positiveweight로refit했습니다. threshold.5·NMS3·native i-4..i+3을고정하고puremodel예측만계산합니다. 참조전체FN분모와known/closedunknown/clipguard를바꾸지않았습니다.

기준은현재조건부CPUscore결합연구정책의검증P58.3838/R49.7418/F53.7175%입니다. 후보P/R이상이면서F엄격증가가필수입니다. 실패뒤후보/threshold를바꾸지않습니다.

## 4. 측정 방법

source/protocol을refit/audit전원격고정했습니다. 내부30설정에서고른후보하나이며outer새정책은1개뿐입니다. 이전outer120+1=121과inner30을구분합니다. 같은검증19에이미반복노출했으므로한번audit했다고freshholdout이되지는않습니다. 전체125의train+val수치는기술적집계이며새선택에쓰지않았습니다.

## 5. 결과

정밀도조건실패,재현율/F조건은충족했습니다. 검증332TP266FP249FN P55.52/R57.14/F56.32%입니다. 기준289/206/292대비TP+43/FP+60이며P58.38→55.52%감소로최종조건실패입니다. 이tradeoff를F1개선만으로채택하지않습니다.

| 분할 · 방법 | TP | FP | FN | P ±3초 | R ±3초 | F1 ±3초 | 반복 수 · 범위 |
|---|---:|---:|---:|---|---|---|---|
| validation · 기준CPU결합 | 289 | 206 | 292 | 58.38% | 49.74% | 53.72% | 보존기준결과·해당분할 |
| validation · 고정순수선형 | 332 | 266 | 249 | 55.52% | 57.14% | 56.32% | 단일동결audit·해당분할 |
| train · 기준CPU결합 | 2240 | 1198 | 2187 | 65.15% | 50.60% | 56.96% | 보존기준결과·해당분할 |
| train · 고정순수선형 | 2594 | 1775 | 1833 | 59.37% | 58.59% | 58.98% | 단일동결audit·해당분할 |
| all_development · 기준CPU결합 | 2529 | 1404 | 2479 | 64.30% | 50.50% | 56.57% | 보존기준결과·해당분할 |
| all_development · 고정순수선형 | 2926 | 2041 | 2082 | 58.91% | 58.43% | 58.67% | 단일동결audit·해당분할 |

CPUrefit fit-loop wall0.343350초는직렬화·후속score·import를제외한범위입니다. 실행본문wall2.635초도초기source검사뒤의범위입니다. GPU/CPU일반속도우열벤치마크나클라우드실행증거가아닙니다.

## 6. 무엇을 놓쳤나 (사례)

정밀도와재현율의교환을동일AI100기준에서관찰했습니다. 이결과만으로라벨출처·검수여부·제작자·CPU실행을원인으로판정하지않습니다. 내부OOF선형P59.65/R58.35/F58.99%와이번valP55.52/R57.14/F56.32%는서로다른자료/선택역할이며차이의원인은별도검증이필요합니다. 새시각사례나threshold검색은추가하지않았습니다.

## 7. 다음 단계에 주는 것 (제안)

제안: 기존inner30고정출력의P/R frontier·원본/fold구성민감도와라벨기준/버전metadata를분석해새학습가설을정리합니다. provenance를품질대리변수로쓰거나검증실패뒤즉시threshold를다시고르지않습니다. 현재실패후보는그대로보존합니다.

## 8. 한계

단일audit은이전검증노출을없애지않습니다. 내부OOF도선택에사용했으므로편향없는최종평가가아닙니다. 같은지원이지만순수모델과여러모델보호결합의비교로구조/가중/결합규칙효과를분리하지못합니다. 원본OID비중복은독립주방/제작자보장이아니고사용자보고기존AI신뢰도를새수치검증했다고주장하지않습니다.

## 9. 재현과 산출물

train_inner_single_audit.py/freeze, runs/train_inner_single_audit_v1에고정내부후보·모델·train정규화/target·125score·단일decision·전체결과를보존했습니다. 독립native mask125·CPUscore재생125오차0·Hungarian375·단일.5/no-reselection·조건실패PASS입니다.

과거GPU저장score와의라벨없는재현성비교는mean/std정확동일,최대score차0.000194609·nativethreshold.5 peak집합125/125동일입니다. 과거GPUtorch2.7.1+cu128과현재CPUtorch2.14.1+cpu로device와라이브러리버전이함께달라device단독원인으로해석하지않습니다. 다른threshold/지원의동일성이나새품질지표를계산한것도아닙니다. historical_score_drift.json에보존했습니다.

## 10. 결론과 남은 일

내부고정후보의단일audit에서P조건실패를확인하고재선택하지않았습니다. 운영Mobile은유지하고Task200은진행중입니다. 다음분석은기존고정출력과기준metadata를읽기전용으로구분합니다.

## 정정 이력

2026-10-26최초보고. outer121/inner30·fit/score재생/과거수치비교를구분했습니다. 새단일audit실패뒤threshold·라벨·분할·가중치를바꾸지않았습니다. 출처/검수상태는품질등급아님정책을유지합니다.


### 감독 문맥 지원과 실제 영상 입력의 구분

common/native는 이 벤치마크가 요구한 보수적인 감독 문맥 유효 범위입니다. common밖native26820표본의 long-context실패 사유에는 coverage/closedunknown26012개가 포함되며 clip문맥부족808·invalid차분100과 겹칠 수 있습니다. 주로 라벨 seam 등 감독 문맥 규칙과 관련된 것이며 실제 영상/embedding 부재나 TCN의 수치 추론 불가능을 뜻하지 않습니다. 동일native의 frozenMobile비교가 불가하다는 설명도 같은엄격guard의 유효출력이라는 조건입니다. padding/guard완화는 다른정책이고 production전체영상 능력을 독립입증한 것이 아닙니다.

이미 저장된 frozen_compare_v2의 historical_point_sensitivity Mobile은 전체125 P59.35/R72.36/F65.22%,검증19 P53.05/R70.40/F60.50%입니다. point mask는 full-contextguard를 보장하지 않는 다른유효성조건이므로 primary strict/native와 섞어 우열을단정하지않습니다. 새선택/실험이 아닌 기존민감도입니다. native지원확대F55.67%를 모든조건에서 최고F라고 부르지않고,참조/지원조건별P/R교환과 함께 해석합니다. 원래 mask·raw예측·분할·학습가중치·라벨은 바꾸지 않았습니다.
