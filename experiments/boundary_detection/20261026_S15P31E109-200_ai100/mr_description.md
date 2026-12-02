Jira: [S15P31E109-200](https://ssafy.atlassian.net/browse/S15P31E109-200) · 분류: [S1][벤치마크] · 변경 유형: 연구·벤치마크

## 왜 필요한가요?

AI 원본100개·129클립의 고정 비교를 보존하고, 분류기와 후보 지원 범위를 나눠 확인했습니다. **같은 공통 지원의 결합은 정밀도 교환이 있었고 두 후속 가설은 실패했습니다. 공통 지원 밖의 짧은 문맥 후보를 더하자 개발 경계를 크게 회복했지만, 지원 확대 효과와 반복 검증을 포함하므로 운영 채택은 하지 않습니다.**

**연구 후속 진행 중 · 완료 전이 대상 아님. 병합·운영 배포 요청이 아닙니다.**

## 무엇이 달라지나요?

- 기존65개 특성을 보존하고 새64개만 같은 encoder·전처리·PTS로 계산했습니다. 특성·raw 결과·실패 로그는 Git LFS를 포함해 공유합니다.
- 초기125클립과 과거 노출4클립을 같은 고정 정책으로 **분리** 확인했습니다. 전체129/100 범위를 검산했습니다.
- 후속 회차는18차원·19파라미터 분류기3개/검증15정책으로 사전 고정했습니다. 배정 학습106클립·77원본 중 실제 정규화·loss에는88클립·71원본·38374행이 참여했습니다. 검증19만 선택에 쓰고 과거4는 최적화에서 제외했습니다.
- 학습 사례12개·10클립의 실제108프레임을 에이전트가 관찰했습니다. AI 일치에도 모호한 화면, 미일치에도 음식 옮기기 변화가 있어 의미 정답이나 오탐 원인으로 단정하지 않습니다. 사람 검수 상태는 바꾸지 않았습니다.
- 별도1170D 가설은 같은38374학습행에서 frozen Mobile 방향정보를 보존했지만 이전18D 결합의 P/R유지·F1상승 조건0/15로 실패했습니다. 새 모델 선택 없이 실패를 보존했습니다.
- 고정18D 추가후보만 시간 지속성으로 거르는 별도15규칙도 조건0/15였습니다. 맞는 후보도 제거되어 재현율이 줄었고 기존 정책을 유지했습니다.
- 지원 확대는 부모18D common예측을 모두 보존하고 native안의 common밖 후보만 추가했습니다. 검증15설정 중6개 통과, λ.001/threshold.65를 선택했습니다. 같은지원의 분류기 단독 개선으로 표현하지 않습니다.
- 지원확대의 학습 사례12개·7클립에서108출력장(고유102프레임)을 실제 관찰했습니다. 참조시각과 같은 후보도 주변후보의 일대일 할당 때문에 미매칭인2건을 구분했고 의미적 오탐으로 단정하지 않았습니다.
- 기존native추가후보만부분집합으로중복억제한15설정은0/15조건실패했습니다. identity외14설정은검증TP를잃어부모지원확대정책을유지했습니다.
- 새CPU 비선형3모델은같은38374행에서GPU초기화없이각12.3~12.8초학습·125clipscore각0.23~0.35초를실측했습니다. 품질조건은0/15로실패해실행가능성과모델품질을구분했습니다.
- 기존선형native예측을지킨CPUscore결합은1/15조건통과했으나검증P여유0.0156%p·고정정책원본제외19중7조건실패·전체125P소폭감소를함께기록했습니다. 조건부개발선택이며운영미채택입니다.
- 이후학습77원본내부3fold에서18CPU모델을학습하고순수OOF inner30설정만선택했습니다. 검증19새배열/metric0으로기존outer노출120을늘리지않았고선형λ.01/.5를내부후보로고정했습니다.
- 내부고정후보하나만전체train에CPUrefit하고검증19에단일audit했습니다. valP55.52/R57.14/F56.32%로P조건실패,임계값재선택0입니다. 과거GPUscore와작은수치차이는있어도native.5예측집합은125/125같았습니다.
- 이후읽기전용으로125CSV/JSON7543행일치·공통policyID를확인하고prompt/executor버전·reported model필드를구분했습니다. 기존inner30의P/R frontier24와고정선형의foldP55.13~63.62%를재집계했으며새모델/정책/선택/입력변경은없습니다.
- 별도 고정 진단에서 같은 Mobile 가중치로 긴 라벨 문맥 제한과 실제 긴 입력 가용성을 분리했습니다. 전체 P63.58/R23.88%→P59.07/R70.07%, 검증19 P51.92/R65.23%이며 평가 허용 범위 효과입니다. 기존 primary와 모델은 유지하고 재생 대조군2개는 과거 예측125/125클립 일치했습니다.

### 핵심 결과

| 비교 | 관찰 | 판단 |
|---|---|---|
| 고정 추가 후보 · 초기125 | F1 34.72→34.89%, TP+10/FP+14 | 작은 개발 차이·정밀도 교환, 운영 채택 근거 아님 |
| 과거 노출4 별도 확인 | F1 25.81→26.25%, TP+1/FP+4 | 독립 holdout 아님 |
| 새18D 분류기 · 검증19 | 동시 P/R 조건 충족0/15 | 기존 모델 유지, 실패 가설 보존 |
| 학습score 결합 · 검증19 | P57.72→58.05%, R24.44→26.68%, F34.34→36.56% | 6/15 사전조건 충족·반복 노출 개발 선택 |
| 같은 결합 · 전체125 | P63.58→63.06%, F34.72→35.97%, 순TP+64/FP+53 | 정밀도 감소를 동반한 교환, 운영 미채택 |
| 1170D 결합 · 검증19 | 이전18D 결합 대비 P/R유지+F상승0/15 | 관찰 최고F37.06%도 P46.49%로 조건실패·선택없음 |
| 시간 지속성 gate · 검증19 | 이전18D 결합 대비 P/R유지+F상승0/15 | 관찰 최고154TP112FP427FN으로 TP−1/FP변화0·선택없음 |
| native 지원확대 · 검증19 | P58.05→58.37%, R26.68→48.02%, F36.56→52.69% | 같은581참조·반복개발선택, 지원범위변경 |
| 같은 지원확대 · 전체125 | P63.06→64.36%, R25.16→49.04%, F35.97→55.67% | 같은5008참조·기술적집계·운영미채택 |
| native추가 중복억제 · 검증19 | 부모P/R유지+F상승0/15 | 반경4초/.65 TP−12/FP−7,부모정책유지 |
| CPU tree · 검증19 | 관찰최고F56.52%도P53.36%로조건0/15 | CPUfit가능·품질선택없음,같은native지원 |
| CPUscore 보존결합 · 검증19 | P58.3682→58.3838%,R48.02→49.74%,F52.69→53.72% | 1/15통과이나P여유매우작음·고정정책민감 |
| 같은 결합 · 전체125 | P64.3606→64.3021%,F55.67→56.57%,순TP+73/FP+44 | 작은P감소동반·운영미채택 |
| train내부 OOF ·106/77원본 | 선형λ.01/.5 P59.65/R58.35/F58.99%,tree동시P/R조건0개 | 다른train선택자료·outer성과와직접우열비교금지 |
| 내부고정후보 단일audit ·val19 | 332TP266FP249FN P55.52/R57.14/F56.32% | 기준P58.38미달·단일.5뒤재선택없음 |
| 기존point-mask 민감도 ·전체125 | Mobile P59.35/R72.36/F65.22% | 기존보존결과·full-contextguard미보장인별도조건·미채택 |
| 실제 긴 입력 가용성 진단 ·전체125 | 같은 Mobile P59.07/R70.07/F64.10% | 긴 이웃 라벨 제한만 분리한 별도 조건·모델 개선 아님 |
| 같은 진단 ·검증19 | 379TP351FP202FN P51.92/R65.23/F57.82% | 반복 노출 자료·재선택0·primary 유지 |

초기125의 common 지원26.17%→native66.03%, 같은 참조 분모의 완화 관측 상한50.84%→96.03%입니다. 상한은 모델 성능이 아니며 큰 차이를 분류기 역량만으로 해석하지 않습니다.

지원확대의대부분은라벨seam등coverage/closedunknown의보수적감독문맥규칙때문에기존common에서제외됐던구간입니다. 영상/embedding부재나TCN수치추론불가능을뜻하지않습니다. point민감도는다른유효성조건이므로strict/native와섞어모든조건의최고F라고주장하지않습니다. production전체영상의새능력을독립검증한것도아닙니다.

## 어떻게 확인했나요?

- 기존/새 특성의 SHA·형상·PTS·지원·fingerprint와 전체129/100 범위를 검산했습니다.
- 초기4500행·과거4의144행 일대일 매칭을 독립 확인했습니다.
- 새 분류기는 train-only 정규화3개·CPU 재생375개·직접 window375개·검증 매칭855행을 통과했습니다.
- 결합 회차는 검증855행·선택125의375행 매칭, 원예측 보존·추가거리·마스크·검증만 선택을 독립 확인했습니다.
- 사례108장의 PNG·RGB 해시, native PTS, 원본 offset 좌표와 요청 범위를 검산했습니다. 시각 주석 겹침은 표시용 연락판만 수정했고 원본 프레임과 추출 영수증은 보존했습니다.
- 1170D는 특성125해시·마스크250·target125·정규화3·CPUscore375(maxerror1.61e-6)·Hungarian855 검산 PASS. 선택이 없어 새 all125 성능은 생성하지 않았습니다.
- 지속성 gate는 commonmask125·후보이웃시계351·baseline보존/부모부분집합285행·Hungarian855 검산 PASS. 새 학습·후보 확대 없이 기존 raw와 실패를 보존했습니다.
- 지원확대는 mask375해시·지원상한Hungarian750clip-mask·검증855/선택375행·부모예측보존·추가common밖/거리조건을 독립 검산했습니다. 추가1818개 중1217매칭/601미매칭, 기존예측21매칭변경으로 순TP+1196/FP+622입니다.
- 같은 native지원에서 frozenMobile을 엄격한 guard로 유효하게 비교할 수 없는 이유를 기록했습니다. TCN파생값의 raw문맥 i-11..i+8이 필요하며 단순mask완화는 unknown문맥을 혼입합니다. 유효출력은 기존 common부분집합입니다.
- CPU모델3개복원·375clipscore재생오차0·mask375/target행/Hungarian855/GPU초기화false PASS. CPU학습·캐시score·복원재생·encoder추출을분리기록했고AWS/Runpod배포증거로표현하지않습니다.
- CPUscore결합은mask375·Hungarian855/375·보호예측/거리검산PASS. 같은고정정책에서원본하나씩제외한민감도는12통과/7실패이며독립CV/재선택이아닙니다. 가상FP1개추가만으로P조건실패하는산술스트레스도실제결과변경과구분했습니다.
- train내부OOF는원본배제3fold·18FIT메타·9fold정규화·636held CPU재생오차0·6설정정확히한번합성·9540Hungarian행PASS. train전체를봤을수있는기존보호예측을섞지않았습니다.
- 단일audit는train정규화1·CPU재생125오차0·native125·Hungarian375·단일threshold.5/no-reselection PASS. 과거GPU와현재CPU는torch버전도달라device단독비교가아니며label-free peak재현성만확인했습니다.
- 읽기전용metadata감사는125쌍SHA/CSV7543행·독립skyline24·fold90합검산PASS. train v5가4388/4427참조를차지하지만같은policyID/버전표시만으로의미기준동일성이나품질원인을단정하지않습니다. provider필드출현수는APIcall/비용/독립annotation수로바꾸지않습니다.
- 기존 비교의 Windows 상태 저장 실패는 별도 보존했습니다. 같은 모델·정책의 IO 재시도 wrapper로 재실행했으며 원인은 확정하지 않았습니다.

## 남은 일과 의존성

AI100의 `reviewed:false`는 사용자가 의도한 정책이며 **의사라벨 학습·검증을 명시 승인**했습니다. 사용자가 기존 신뢰도 검증·모델 오차 수용을 알린 것이며 우리가 새 신뢰도 수치를 검증한 것은 아닙니다. 일시적인 승인근거 확인 보류는 해제됐고 이력은 보존합니다. AI출처·검수상태는 그대로이며 사람GT로 재분류하지 않습니다.

사용자정정: human_reviewed/ai_generated는출처·검수상태이지품질등급이나자동학습가중이아닙니다. 기존16개도기준일관성을따로확인해야하며자동상위/유일정답으로우선하지않습니다. 이번class positive/sampleweight는train target불균형기준으로계산한값이며검수여부가중이아닙니다. 현flags·분할·사전가중치를임의변경하지않았습니다.

validation19는반복노출개발선택용입니다. 여덟 후속가족의 outer120회+단일audit1+신규 입력 가용성 진단1=추적122회이며 train내부OOF30설정과 재생 대조군2개는 구분합니다. 중복제거 고유정책수 또는 초기 고정 민감도를 포함한 전체 프로젝트 탐색수가 아닙니다. metadata/frontier감사는 새평가0입니다. OOF도 내부선택용이라 최종평가가 아니고 이전 outer노출이 사라지지 않습니다. 과거4는 새학습·후속 평가에서 제외했습니다. 원본OID 교집합0은 독립 주방/제작자 증명이 아니며 공식 최종6 목록·비중복은 미확인입니다. MR !95 소스를 참조하므로 병합 순서 확인이 필요합니다. 이번 진단은 labelpoint-known과 물리적 rawcontext-valid를 구분했으며 primaryguard/라벨/분할/가중치는 보존했습니다. 유료호출·새서버설정·운영채택은 없습니다.

## 리뷰어가 봐 주세요

1. 초기125·과거4·새 학습 회차의 범위가 섞이지 않는지
2. 참조 전체 FN 분모와 지원 상한을 함께 보고하는지
3. 단독 실패의 fallback과 별도 결합회차의 조건·tradeoff가 분리되는지
4. 지원확대 효과·의사라벨 계보·기록된 source그룹과 실제 독립성이 구분되는지

<details>
<summary>상세 근거와 코드 읽기</summary>

- [Jira 작업](https://ssafy.atlassian.net/browse/S15P31E109-200)
- [코드 따라 읽기](http://127.0.0.1:8766/read/S15P31E109-200)
- 고정 비교: `experiments/boundary_detection/20261026_S15P31E109-200_ai100/method_report.html`
- 작은 분류기: 같은 폴더의 `short_linear_report.html`
- 학습score 결합: 같은 폴더의 `linear_union_report.html`
- 에이전트 사례 관찰: 같은 폴더의 `visual_union_report.html`; 1Hz9장/사례·비맹검·사람 검수 아님
- 1170D 조건실패: 같은 폴더의 `full_mobile_union_report.html` · fit 전 커밋 `6ebf1f94398311b4aa183a7d35166d9921ffbc79`
- 시간 지속성 조건실패: 같은 폴더의 `temporal_gate_union_report.html` · 평가 전 커밋 `bfc3d21c968231c02278f865e4ee14b3ba3b5280`
- 지원확대: 같은 폴더의 `native_extension_union_report.html` · 평가 전 커밋 `55c1422dc10a012c8722e524f03641f2cdcd8e9c`
- 지원/계보 감사: `runs/native_comparability_audit_v1`, `label_input_scope_addendum.json`, `ai100_explicit_fit_authorization_addendum.json`
- 지원확대 실제사례: `native_extension_visual_report.html`, `runs/native_extension_visual_review_v1` · 추출전 커밋 `068e57a20001f9d387af261ba3dd604392d71f79`
- 중복억제실패: `dedupe_native_union_report.html` · 평가전 커밋 `e3047b02150286ad39b8fb72306ed5c65ba6618f`
- CPU학습실증/품질실패: `cpu_tree_native_union_report.html`, `cpu_tree_timing_scope_addendum.json` · fit전 `cb6089162a60602fa6ad147e054e1faa8d7b5251`
- CPUscore결합/취약성: `cpu_tree_complement_report.html`, `runs/cpu_tree_complement_accounting_v1` · 평가전 `b287ee9046ed734d9253614ad9f773e207c7c0fb`
- train내부선택: `train_inner_oof_report.html`, `label_provenance_not_quality_addendum.json` · fit전 `182ba4f30617eabbda5f6b66de008772517b0a7a`
- 내부후보단일audit: `train_inner_single_audit_report.html`, `support_scope_interpretation_addendum.json` · fit/audit전 `134875ce9e254980778656c77f1988e21fc649f8`
- 읽기전용기준/frontier감사: `label_criteria_frontier_report.html`, `runs/label_criteria_frontier_verification_v1` · Pretendard내장SVG/PNG포함
- 라벨 문맥/실제 입력 진단: `raw_context_diagnostic_report.html`, `raw_context_diagnostic_handoff.json`, `runs/raw_context_diagnostic_verification_v1` · 추론 전 `018e3d2f32754872b9fcbb76d94e905d181ce741`
- 실행 전 코드: 단독 `f690a22b0fd24c0eac466bc5fce0928fdf5bc5c8` · 결합 `b8bf1ba56e4c508a3e8e3c145dda2d2c925ca039`
- 원시 결과: `runs/frozen_compare_v2`, `runs/historical4_confirm_v1`, `runs/short_linear_v1`, `runs/linear_union_v1`
- 검산: `runs/full_coverage_verification_v1`, `runs/short_linear_verification_v1`, `runs/linear_union_verification_v1`

</details>
