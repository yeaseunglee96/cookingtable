# 같은 영상 문맥을 유지하면 계산 윈도 경계를 줄일 수 있는가?

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준의 Codex 세션 · 2026-10-27 · 중간 연구 결과·제안 |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S15P31E109-1 |
| 질문 | 기존 AI100의 문맥 단절은 무엇이며, 지속 문맥과 가벼운 색상 신호를 어떻게 비교할 것인가? |
| 대상 | AI100 원본100·129클립의2,399윈도 감사; 기노출 개발3편432초·사람32경계; 별도 TRAIN2편71.77초·73고유프레임 |
| 정답 성격 | 감사: D 미검수 AI 초안; 개발 비교: B 개인 사람 검수 경계. 새 AGY 라벨은 D이며 사람 정답으로 승격하지 않음 |
| 평가 층 | 후보 위치; 라벨 문맥 provenance 감사. 재료·조리 의미 정확도는 미평가 |
| 판독 주체 | 기존 AGY 콘솔 동일 대화. 요청 Gemini3.8Flash/medium, provider 실제 모델·설정 미확인. HSV는 판독 없음 |
| 매칭 · 허용 오차 | frozen_v3 원본의 earliest-feasible 최대 cardinality 일대일 매칭 · ±1·3·5초 |
| 예산 | 기존107장·TRAIN38장·event-first38장 보존. 두번째 TRAIN35장은3배치, D2개발120장은10배치·교정0으로 완료. 직접 API/RunPod/새headless모델0, 원래 usage는 합산·청구 환산 안 함 |
| 기준선 · 상한 | frozen baseline와 mobile 저장 예측 · 상한 없음 |
| 개발 · 평가 분할 | contextual 경계 비교는 기노출 human-development107초·120초의 별도 회차, 저비용 대안 비교는 사전 선택 개발3편. 신규 TRAIN라벨은 기존 dataset2클립; sealed test4/final 새 사용 없음 |
| 코드 · 자료 | 커밋 직전 작업본. audit.py·compare_dev.py SHA와 입력 SHA는 각 run에 기록. 기존 MR95·96과 별도 회차 |
| 모델 · 비용 | API 신규0. AGY raw counters는 배치별 보존, 합산·청구액 환산 안 함. 실제 사용량 의미·비용 unknown을0으로 표시하지 않음 |

![실제 감사와 개발 비교 흐름](flow.svg)

**그림 1.** 기존 데이터는 읽기 전용으로 감사한다. 새 라벨은 같은 AGY 대화에서 검증하며, 비교 집단과 측정 범위를 분리한다. 운영 모델 교체 흐름이 아니다.

## 요약

**쉽게 말하면:** 기존 AI100은 프레임 한 장씩 따로 판독한 데이터가 아니다. 여러 프레임을 담은 윈도를 보지만 대화가 이어지지 않는 처리였다. 지속 문맥의 라벨과 가벼운 색상 변화 신호를 한 개발영상에서 비교했으며, 아직 전체 성능 향상으로 결론내릴 수 없다.

- AI100 단계7,197개 중 AGY558개는 각각 다른 conversation ID, API6,639개는 별도 요청이다.
- 후속 원문 영수증 감사에서 AGY558개의 conversation/SUCCESS, API6,639개의 HTTP200/STOP·modelVersion·usageMetadata가 phase 기록과 모두 일치했다. 새 호출은 없다.
- 동일 개발영상 ±3초에서 contextual 문자열 전환점 TP14/FP0/FN5, frozen mobile TP8/FP5/FN11이다. 의미 정확도·독립 일반화 결과가 아니다.
- HSV 고정 top13은 TP8/FP5/FN11로 mobile보다 나아지지 않았다. HSV 기본 채택은 보류한다.
- 새 TRAIN38장 검증은 완료됐다. 30초 이음새가 사라졌지만 짧은16초 이벤트도 묶였다. 재감사12장에서 별도 이벤트를 다시 구분한 AI 제안이 나왔으나 원본 초안에 자동 적용하지 않았다.
- 별도 event-first v2는38프레임의 단계·이벤트·재료불확실성을 분리했다. raw13그룹, 보수적인 파생 연결7그룹이며 모두 미검수다. 스키마 거절1회와 단 한 번의 교정을 보존했다.
- 같은3영상에서 HSV·RGB·명암보정·윤곽 조건 모두 frozen mobile보다 ±3초 F1이 낮았다. 추가 임계값 탐색 없이 전환을 보류했다.
- 실제 연구 소유자 API에107/38/35프레임을 등록했다. 원본 SHA/PTS/라벨 readback, idempotent replay, 역할 경계를 확인했으며 고객 media 결과는 바꾸지 않았다.
- 두번째 TRAIN35/35도 같은 대화에서 실제 이미지·문맥 체인을 통과했다. 기존6개 phase의6대화와 다른 provenance이며, 구간 수는 기존9·새9로 같아 품질 개선으로 해석하지 않았다.
- 후속 D2는 이전 개발3편 중 두번째120초 원본이며120/120장 검증을 통과했다. 사전 고정 ±3초 진단은4TP/4FP/0FN·F1 0.666667, 저장 mobile은4/6/0·0.571429다. 사람 경계4개의 기노출 영상 한 편이며 앞선107초와 합산한 독립 점수가 아니다.

## 1. 질문과 범위

기존 frozen human16 결과의 TP190이 같더라도 새로 놓친30개와 복구한30개가 서로 달랐다. 그중23개는 mobile 예측이3초 이내에 없고7개는 경쟁 예측이 있었다. 의미·문맥·시각 신호 중 어디에서 손실이 생기는지 분리할 필요가 있다.

이번 회차는 기존 원본·stop·라벨·체크포인트를 바꾸지 않는다. 과거 MR95/96, Task200 입력 가용성 진단과 별개이며 기존 runtime 서비스 media-analysis-only를 의미 라벨 결과로 바꾸지 않는다.

## 2. 정답 자료

| 정답 세트 | 영상 | 경계 | 성격 |
|---|---:|---:|---|
| frozen human-development의 dccab305e722 | 1 | 19 | B 개인 사람 검수, 이미 개발에 노출 |
| 동일한 이전 decode선정 개발3편 | 3 | 32 | B 개인 사람 검수, 위107초 영상 포함; 두 행을 합산하지 않음 |
| AI100 최신 manifest | 129클립/100원본 | 이 회차에서 정답으로 사용 안 함 | D 미검수 AI 초안 |

새 AGY 라벨 작성에 기존 AI 라벨이나 사람 경계를 제공하지 않았다. 107초영상은 AI100 원본 SHA와 일치하지 않아 양 집단의 정확도 차이를 계산하지 않는다. 기존 마스크가 제외한 계산 이음새를 새 정답으로 복원하지 않는다.

## 3. 방법과 비교 대상

| 이름 | 무엇을 하는가 | 역할 |
|---|---|---|
| frozen baseline | 기존 저장 예측19개 | 비교 기준 |
| frozen mobile | 기존 저장 예측13개 | 비교 기준 |
| contextual exact-label grid | 완료된1fps107프레임 초안의 동일 문자열 그룹 전환14개 | 제안, 경계 진단만 |
| HSV top13 | RGB64×64의8×8×8 HSV histogram 인접 L1, local peak와2초 NMS | 단순 기준선 |

바꾼 요인은 후보 산출 방법이다. 원본·사람 경계·매칭·허용 오차는 고정했다. HSV 후보 수13은 기존 mobile 예측 개수에서 고정했으며 사람 점수로 탐색하지 않았다. 전체 영상을 보고 topK를 고르는 offline 방법이므로 온라인 지연과 비교하지 않는다.

## 4. 측정 방법

### 품질 비교의 고정 조건과 방법 처치

같은 모델·같은 예측 구현 코드여야만 품질 비교가 가능하다고 제한하면 방법 간 비교 자체를 막게 된다. 저장된 같은107초 입력·frozen GT19·같은 평가기·±3초·같은 F1 규칙에서는 baseline/mobile/contextual/HSV의 경계 위치 품질을 비교할 수 있다. method/config/model/예측 구현 코드와 후보 수는 비교할 처치 또는 그 결과다. AGY provider 실제 정체가 unknown인 것은 새 추론을 재현하는 한계이며, 이미 SHA로 고정된 예측과 같은 정답에서 점수를 다시 계산하는 것과는 별개다.

| 구분 | 고정하거나 구분할 내용 |
|---|---|
| 품질 metric 고정 조건8개 | 입력 집합 hash, truth version·정확한 정답 subset, split, evaluator version, tolerance, unit, denominator 규칙·정답 집단, 측정 scope |
| 처치 | 방법, config, model, 예측 구현 코드; 전처리·문맥·후보 budget 차이도 함께 기록 |
| 별도 한계 | 실제 provider 정체·추론 재현성 unknown, 기노출 한 편, 인과 ablation·일반화·재료 의미 정확도 미검증 |
| 지연·비용 | 각각 같은 clock endpoint·작업 범위·resource policy·청구 단위·관측 coverage가 있어야 비교; 품질 비교 가능 여부에서 자동 승격하지 않음 |

분모 일치는 같은 정답19개·집계·F1 계산 규칙을 뜻한다. 방법별 TP+FP나 F1 분모의 결과 숫자까지 같아야 한다는 뜻이 아니다. GT19/±3초에서 contextual F1 0.848485와 mobile 0.500000의 차이+0.348485는 이 기노출 표본의 경계 위치 결과 차이다. HSV와 mobile은 모두8TP/5FP/11FN·F1 0.500000으로 개선이 없다. 과거 tolerance5 결과나 개발3편32경계와 섞지 않는다.

metric-conditions1은 실제 저장 점수의6쌍 비교와 고정 조건 불일치/미확인·처치 변경 등22개 검사를 통과했다. 이 legacy comparison_eligible=false를 provider 미확인만으로 위 경계 품질 비교까지 막는 근거로 사용해서는 안 된다. 모델·OPS·service는 이후 정확한 metric별 의미와 wire에 합의했다. 기존 group/run·method/config·condition fingerprint와 전체 flag는 바꾸지 않고 optional metric_comparisons를 추가한다.

**합의 완료·구현 대기:** 새 참조 left/right의 group_id/run_id는 기존 문자열 source key이며 UUID가 아니다. POST 입력은 합의된15필드, GET 읽기는 여기에 서버 계산 출력 전용 right_minus_left:Number|null을 명시적으로 허용한다. source key와 quality 값·8고정 조건·증거를 서버/OPS가 독립 검증하며, free-text quality.scope의 TP/FP/FN 문구와 canonical invariant.scope의 문자열 일치를 요구하지 않는다. metric-wire1의6입력·오프라인 GET fixture·닫힌 schema·key/value 검사26개가 통과했다. 출력 fixture는 실제 backend verdict가 아니다. 실제 READY 전에는 새 metadata를 POST하지 않는다. 새 모델/worker/run 실행은 없으며 원본 native35와 다른 축의 null도 유지한다.

실행 전에 protocol.json을 작성하고 후보를 계산했다. frozen evaluator의 두 함수를 AST에서 추출해 그대로 사용했다. 저장된 baseline/mobile의 ±1·3·5초 지표를 재현한 뒤 새 후보를 같은 매칭에 넣었다. 문자열 전환은 동의어 병합·정답 미세조정을 하지 않았다.

HSV 시간은 JPEG 해시·읽기·64×64 변환·HSV histogram·후보 선택 범위다. 원본 decode·모델·업로드·큐·서비스 E2E는 제외한다. 다른 방법의 같은 범위 시간이 없어 속도 배율을 주장하지 않는다.

## 5. 결과

| 방법 | 후보 수 | TP/FP/FN ±3초 | P/R/F1 | 반복 수 · 범위 |
|---|---:|---|---|---|
| frozen baseline | 19 | 11/8/8 | 57.89/57.89/57.89% | 저장 결과1회 재현 |
| frozen mobile | 13 | 8/5/11 | 61.54/42.11/50.00% | 저장 결과1회 재현 |
| contextual 문자열 전환 | 14 | 14/0/5 | 100.00/73.68/84.85% | 기존 초안1회, 개발 진단 |
| HSV top13 | 13 | 8/5/11 | 61.54/42.11/50.00% | 로컬1회 |

HSV 한 회차 시간은0.742254초다. 측정은 해당 run의 scope에 한정한다. AI100 감사 JSON hash/read/집계 시간은 audit-v1의 measurement에 있으며 모델 추론시간이 아니다.

기존 packaged frame evidence에는 원본 PTS가0/2,399윈도 기록돼 있다. 이것은 과거 추출이 틀렸다는 증거가 아니다. 새 run은 target1초와 원본 PTS를 모두 보존한다. 2,270개의 내부30초 grid edge는 오류로 확정할 수 없다.

별도 TRAIN37.5초 클립은 같은 AGY 세션·대화에서38/38 실제 이미지 tool receipt, frame/prompt SHA, 원본 PTS와 context chain을 통과했다. 기존6구간의 경계7·9·16·22·30초에 비해 새 동일문자열4구간은7·10·22초다. 계산30초 제거와 별도16초 이벤트 병합이 함께 발생했다. 기존 라벨도 AI 초안이므로 이 차이만으로 오류율을 계산하지 않는다.

동일 대화의 후속12장 재감사는12..15초 초록색 strips,16..21초 빨간색 strips,22..23초 국물 transfer를 구별했다. 감사 모델이 채소종을 추정했다고 명시했으므로 구체 재료명은 확정하지 않는다. 최초 초안·새 감사 제안은 둘 다 보존하며 사람 검수·의미 정답으로 표시하지 않는다.

다음 표는 별도 **동일3영상·432초·432샘플·32사람경계** 조건이다. HSV/새3조건은 같은 software RGB64 바이트와 원본 PTS를3/3검증했다. frozen 신경망 예측은 과거 캐시이며 새로운 동일시간 추론이 아니다. 후보 수는 각 영상의 frozen mobile 수로 고정했고, TCN baseline은 예산이 달라 별도 표시한다.

| 방법 | 후보 수 | TP/FP/FN ±3초 | P/R/F1 | 반복 수 · 범위 |
|---|---:|---|---|---|
| frozen baseline | 78 | 23/55/9 | 29.49/71.88/41.82% | 기존 예측 재현1회 |
| frozen mobile | 52 | 18/34/14 | 34.62/56.25/42.86% | 기존 예측 재현1회 |
| HSV | 52 | 17/35/15 | 32.69/53.13/40.48% | 고정조건1회 |
| RGB 평균절대차 | 52 | 13/39/19 | 25.00/40.63/30.95% | 고정조건1회 |
| 채널별 명암차 median 보정 | 52 | 12/40/20 | 23.08/37.50/28.57% | 고정조건1회 |
| gray 전방 gradient 차이 | 52 | 12/40/20 | 23.08/37.50/28.57% | 고정조건1회 |

HSV회차 probe/PTS41.344321초, decode/resize57.364740초, histogram/선택0.043364초였다. spatial회차는 parent RGB/PTS를 재현하며 decode/capture55.568552초, 추가 표현 계산 RGB0.015538/명암보정0.060994/gradient0.023567초였다. 이는 서로 다른 범위의 단계 측정이다. 공통 ndarray 변환은 표현 타이머 밖이고, 명암보정은 앞서 계산된 delta를 재사용한다. 독립 end-to-end 속도 배율로 비교하지 않는다. private RGB cache5,308,416바이트는 공유 Git/HTTP에서 제외한다. 독립 graph 최대매칭 검산은 HSV회차27조건, spatial회차54조건을 통과했다.

event-first 회차는 source identity/PTS/실제 이미지38개와 event assertion38개를 모두 검증했다. 재료 identity는38개 모두 appearance-only/null이다. 원시 primary label13그룹은 hand pause/정리 구간을 별도로 만들기도 했다. 단일2프레임 규칙은 같은 단계·같은 material/event인 transfer 양 끝 사이의 stage만 연결해7개 interval 후보를 만들었다. 원래 프레임 관측은 수정하지 않았고 인식된 이벤트 프레임 라벨은 전부 보존했다. 구간 수 감소는 정확도 지표가 아니다.

24..35초의 최초 응답은 `event_type/quantity` 등 다른 스키마를 반환해 거절됐다. 원본 dispatch/result는 원래 위치에 보존하고, 같은 대화의 명시적 JSON Schema 교정1회만 추가했다. 최초4전송 계획과 이후 최대5전송 addendum을 각각 기록했다. 검증된 고유38프레임 외에 거절 응답의12이미지 방문을 별도로 센다. 마지막2프레임은 schema 파일을 명시적으로 읽고2개 정확한 관측으로 완료했다. provider 내부 호출 수·청구량은 여전히 미확인이다.

실제 Task214 RESEARCH-owner metadata 등록은107초 `6be76dfe-fc06-4fcc-afa9-c540fa98f6eb`,37.5초 `73636abc-1cc2-4a36-8ec3-0f07e4a51391`,각 revision1이다. 원본 producer SHA/프레임SHA/PTS/영어 라벨·설명은 path-free 별도 DTO로 변환했고 원본은 바꾸지 않았다. 두 POST/ownerGET200, 같은 key replay200·동일ID/revision, 다른 연구 소유자404, CUSTOMER/WORKER/OPS403을 확인했다. 모델 호출이 발생한 업로드라는 주장은 하지 않는다. 실제 OPS observation `3f450284-2124-4c4b-8bce-09695e69fde5`는3그룹6회차와 별도 producer/source/query clocks를 반환하고 모든 자동 비교 eligibility는 false다.

### 두번째 TRAIN 입력으로 같은 대화와 영상별 상태 격리를 검증했다

저가 시각 조건의 실패 뒤, TRAIN 후보 중 길이8~60초·원본1280×720이하·32MiB이하 조건을 만족하는4개에서 길이순·SHA순으로 선택했다. 선택 당시 후보의 과거 라벨은 읽지 않았고 AGY에도 제공하지 않았다. 원본 `cc0b550e9a9d`는34.266667초·12,156,716바이트·H264 High·30fps·1280×720이며 이미 AI 학습에 노출된 TRAIN이다. 새 holdout으로 취급하지 않는다.

원본1,028프레임의 time_base1/15360과 PTS를 읽어1fps 목표0~34초에서 첫 실제 프레임35장을 골랐다. 같은 기존 AGY session5e91924c/conversation95fc41e4에서12+12+11장3배치를 보냈다. 첫 배치에 다른 영상의 재료·도구·단계를 현재 영상의 증거로 쓰지 말라는 상태 초기화를 명시하고, 이후 현재 영상의 요약 SHA·prefix SHA만 이어갔다. 실제 JPEG열람35건·frame/prompt SHA·정수PTS·시간·스키마·context chain을 통과했고 거절·교정은0이다. 이 수치는 의미 정확도가 아니다.

과거 같은 원본은2개30초 core window·6개 segment/describe/audit phase에서 대화ID6개를 썼고 원본PTS는 해당 묶음에 기록돼 있지 않았다. 새 초안은 구간9개로 과거9개와 같다. 과거 경계3·5·9·14·23·24·26·30초와 새 동일문자열 경계3·4·6·8·14·23·25·26초가 다르다. 새 chunk 경계12·24초 및 과거 계산 경계30초에는 문자열 전환이 없다. 계산 이음새 감소가 실제 사건의 정확한 보존이라는 뜻은 아니며 사람 검수·과분할/누락률을 계산하지 않았다.

3배치의 호스트 logged createdAt→completedAt 합은737.166초다. bridge 전달·이미지/텍스트 tool 열람·provider turnaround를 포함하고, 대기 간격·입력 준비·service E2E를 포함한 전체 시간이나 순수 model latency가 아니다. 실제 provider 호출 수·모델·thinking·청구량은 unknown/null이다. 원문 CLI counter는 따로 보존하고 합산·차감하지 않았다.

독립 export 원본 SHA는 `afefa7a836905d7385456fbebfc4defec5dce5376dd6d184d2c3b1daa69910e3`다. 실제 RESEARCH draft `e6e0e56d-7be3-4941-ba24-3bb438d62ab0` revision1에 등록해 owner GET·35프레임 exact readback·동일 key replay·다른 연구 소유자404·CUSTOMER/WORKER/OPS403을 확인했다. metadata publisher가 처음에는 기존38/107장 guard로35장을 HTTP 전 거절해 그 실패를 보존했다. 검토한3개 sourceSHA→count pair로 제한한 뒤 등록했으며 기존3payload는 Windows CRLF를 포함해 byte-identical 검산했다. native 원본과 과거 실험을 덮어쓰지 않았다.

이 원본은 실제 소유자 upload/finalize·자동 worker·명시적 grant를 거쳐 단 한 번 게시됐다. publication ID는3112e1fe-0f76-406a-bb0b-1609ffe3f8d4, revision1, projection11,585바이트·SHA256 `3ce1cc6969d4b35a2705094b8312668dee7fcadb3a444aff89f714c29d76524f`다. durable intent를 기록한 한 번의 POST가 HTTP200/replayed=false를 반환했다. B2C 실제 브라우저와 서비스가35개 원본 행·SHA·target/PTS·revision 일치와 Bob404를 독립 확인했다. 브라우저의 ETag는 CORS 노출 제한으로 null이며 별도 HTTP 검증의 ETag는 projection SHA와 일치했다. 권한·CORS 변경은 하지 않았다.

OPS는 같은 요청85732eb3의 media 결과가 revision8·914바이트·SHA256 `96e703f0e54a8c6d7b421d79834ee8e7ecf943bd43b70b1fcf22e28c4efb1fa0`로 유지됨을 확인했다. probe0.0575686초·decode0.1915499초·process0.5103915초는 first5초/120프레임 CPU 경로의 실측이다. 원본34.27초 전체 decode·라벨 생성 시간·게시 지연·품질 점수가 아니다. 게시 및 독립 readback은 추가 모델 호출이나 worker 재실행을 만들지 않았다. 원본 grant·private HTTP 영수증은 공유 자료에서 제외했다.

## 6. 무엇을 놓쳤나 (사례)

| 영상 | 시각 | 사건 | 결과 | 원인 분류 | 설명 |
|---|---|---|---|---|---|
| dccab305e722 | 12·25·68·69·88초 | 기존 사람 경계, 의미 재판독 안 함 | contextual 매칭 미할당 | 정답 모호 | 군집 경계의 매칭·granularity 차이 가능; 원인 미확정 |
| dccab305e722 | 40·43·48·52·91초 | 의미 재판독 안 함 | HSV unmatched | 기타 | 색상 변화 후보가 사람 경계에 할당되지 않음; 실제 영상 원인은 아직 판정하지 않음 |
| TRAIN ab09b7ac8406 | 16초 부근 | 빨간색 재료 strips transfer, 구체 종 미확정 | 최초4구간에서 별도 전환 없음; 후속 AI 감사는 구분 | 기타 | 원인 미확정. 문맥 일관성이 짧은 이벤트를 병합할 위험. 사람 정답 없이 누락 확정이나 정확도 계산은 안 함 |
| TRAIN event-first v2 | 3·13~14·18~19초 | AI가 stage로 기록한 transfer 사이 정리 구간 | raw13·파생7구간 | 기타 | 파생 규칙은 그룹만 연결하며 원래 stage 관측이나 이벤트 프레임을 변경하지 않음. 사람 품질 미판정 |
| event-first v2 | 24~35초 배치 | 다른 JSON필드명 출력 | strict거절·교정1회 | 기타 | 스키마 drift 원인은 미확정. checkpoint 동시성은 인과 증거로 취급하지 않음 |

매칭된 시점은 minimum-distance 정렬이 아니다. 인접 경계 경쟁으로 missed 목록의 개별 항목은 다른 동등 cardinality 매칭에서 달라질 수 있다.

## 7. 다음 단계에 주는 것

**Registry 상태 정합성:** 완료된 OPS snapshot만으로 원본 producer run의 완료까지 확인한 것은 아니었다. 원본 key `d2/contextual-exact-label-grid`의 UUID6a4e8053은 running인 채, 같은120장·10배치의 저장 결과 진단 key `d2/contextual_exact_label_grid`가 별도로 completed였다. 서비스와 정확한 envelope·해시에 합의한 뒤 한 번의 metadata POST를 실행했다. 원본 UUID는 completed, 기존 method/group/config는 그대로이며 owner 상태 이벤트는1→2건이다. OPS observation557896a1은10그룹·18record를 반환하고 campaign은 active다. 정규화 registry의12그룹·20run key는 변하지 않았다. Full snapshot의18개 reported-state 이벤트 중 실제 원본 완료 전이는1건이며 나머지17건은 기존 상태의 재보고다. 새 라벨링·모델/worker 실행·두번째 모델 실험은 없었다. 실제 영수증과 owner/OPS 조회 근거는 registry-completion-verification.json에 보존했다.

후속 v11 observation `d9b8fea5-3284-4fdf-9710-a1cd8466c330`은 같은 GT19/±3초의 저장 결과4개를 명시적인 진단 view로 추가했다. 최신 OPS는11그룹·22record, 전체 registry는13그룹·24key다. 이4개 view는 과거에 저장한 baseline/mobile/contextual/HSV 점수이며 새 모델 실행4건이 아니다. 원본 D2는 completed를 유지하고 v11의 완료 상태 재보고로 이벤트가2→3건이 됐다. 새 완료 전이나 새 실험은 없었다. 새 current는 TRAIN38의16초 전환·HSV107 개선 없음·이미 완료된 HSV3 결과를 반영한다.

### D2: 고정 개발120초의 후속 진단

이전 decode 개발3편의 길이 순서에서 두번째 원본714664eea0a8을 선택했다. 기존 기준선·사람 경계가 이미 노출된 자료이며 새 정답을 모델 입력에 주지 않았다. 같은 AGY 대화에서 새 영상 상태를 구분하고10배치·교정0으로120장을 완료했다. 원본 SHA·프레임 SHA·실제 원본 PTS·이미지 열람·문맥 체인이 모두 통과했고 native SHA는 `050f7272fe702c73ec1f2fd5eda19d811a5fd6e969764807d8bba5cab2a50f5f`다.

| 같은120초 원본의 방법 | 예측 | TP | FP | FN | ±3초 F1 |
|---|---:|---:|---:|---:|---:|
| frozen baseline | 19 | 4 | 15 | 0 | 0.347826 |
| frozen mobile | 10 | 4 | 6 | 0 | 0.571429 |
| contextual exact-label grid | 8 | 4 | 4 | 0 | 0.666667 |

고정 mask·최대 cardinality 일대일 매칭·±1/3/5초를 유지했고 독립 graph 검산9회가 일치했다. ±3초를 사전에 주 지표로 정했다. 미매칭 전환은56·57·112·114초다. 56·57초의1초 라벨과112·114초의 짧은 왕복 전환은 저장 AI 주장일 뿐 실제 의미가 검수된 것은 아니다. 111초 예측은113.533초 사람 경계와 먼저 매칭돼 인근 전환이 경쟁한다. 이 FP를 허구 조리행동으로 단정하거나 사람이 놓쳤다고 자동 정정하지 않았다. 새 chunk/30초 이음새의 일괄 문제라는 근거도 없다.

별도 d2-structure1은 사람 경계·임계값 없이 저장된120개 라벨 문자열을9개 구간으로 나눴다. A→B→A 문자열 패턴5개를 기록했으며 원래 라벨 복원과 샘플 순서·전체 보존 검사를 통과했다. B가 짧은 이벤트인지, 허구인지, 기본 단계가 A인지 판정하지 않는다. 모든 B를 유지한다. 표본 개수는 연속 원본 영상의 정확한 행동 지속시간이 아니며 구간9개를 새 품질 지표나 새 모델 실행으로 취급하지 않았다. 원본 초안·사람 경계·registry는 바꾸지 않았다.

10배치 createdAt→completedAt 합2681.653초는 bridge·이미지/텍스트 도구·provider turnaround의 같은 호스트 로그 시계다. 준비·배치 사이 간격·평가를 제외하며 순수 모델 지연·서비스 E2E·비용 비교가 아니다. 실제 provider 호출 수·모델 정체성·청구 비용은 unknown/null이다. D2는120초로 고객60초 한도를 초과하므로 연구 전용이다. 별도 완료 조건 버전으로 OPS에9그룹·17run을 공급했으며 조건이 다른 자동 delta는 모두 비활성화했다. 다음은 저장된 단계/짧은 이벤트 표현의 안정성을 감사하되 이 노출 영상에 맞춘 smoothing·threshold·정답 정리는 하지 않는 것이다.

HSV의 단독 개선 근거는 없다. contextual의 한 개발영상 경계 일치도는 유망한 진단이지만 비용·의미 정확도·다른 원본 성능이 미확인이다. 운영 채택은 보류한다.

TRAIN37.5초38장 v1·재감사·event-first·구간연결 제안과 두번째34.27초35장 v1을 각각 보존했다. 같은3개 사람 개발 원본의 저가 시각 조건도 모두 기록했으며 더 유리한 threshold/tolerance를 사후 선택하지 않았다. 새35장의 실제 고객 publication과 독립 readback은 완료됐다. 다음은 이전에 선정한 개발3편 중 두번째120초 원본의 같은 대화1fps 라벨과 고정 사람 경계를 비교하는 별도 D2 진단이다. 이 원본은60초 고객 한도를 초과하므로 연구 전용이며 기존 고객 게시를 바꾸지 않는다. API 수치 예산 미확인은 API만 분리하며, 기존 AGY route·로컬 검증은 계속한다.

### 단순 합집합과 기존 embedding도 같은 조건에서 확인했다

후속 candidate-support1은 저장된 예측만 읽어 분석했다. mobile은52후보에서18TP·34FP·14FN이다. mobile+HSV의 중복 제거 후보 풀은99후보에서28TP·71FP·4FN, F1 0.427481로 mobile 0.428571보다 높지 않다. 여러 방법의 단순 합집합은155후보·28TP·127FP·4FN, F1 0.299465다. 후보 주변에 있는 사람 경계는31/32이지만 일대일로 매칭되는 것은28개다. 한 후보가 이웃 경계를 함께 덮을 수 있으므로 support를 recall로 부르지 않는다. 별도 최대 graph 매칭과 정렬 매칭54건이 기존 수치를 재현했다. JSON 읽기·계산만0.0027661초이며 영상·모델·서비스 속도가 아니다.

다음 대안 cached-embedding1은 같은3편의 기존 MobileNet576D feature 캐시 SHA를 원래 extraction receipt와 대조하고 새 추론 없이 인접 cosine 거리만 계산했다. 실제 저장 PTS도 앞선 원본 probe와3/3 일치했다. 같은52후보 상한, 고정 peak/NMS2초에서16TP·36FP·16FN, F1 0.380952로 mobile보다 낮아 채택하지 않았다. 캐시 읽기0.0133429초·cosine/선택0.0031316초·매칭0.0002123초이며 과거 encoder 비용은 포함하지 않는다. 역사적 MobileNet 정체성을 Gemini로 바꾸지 않았다. 새 모델 추론·decode·학습·API 호출은0이다.

입력 영상은 같아도 embedding은224 letterbox, HSV/spatial은64RGB이므로 인과적인 표현력 비교나 동일 비용 비교가 아니다. 이 결과는 단순 색상·화소·embedding 변화의 파라미터 탐색을 넓힐 근거가 되지 않는다. output-budget1에서는 저비용 대안의 비교를 위해 mobile의 기존 출력 수를 각 영상의 후보 상한으로 삼았을 때의 필요조건을 확인했다.107초 영상의 사람 경계19개에 후보 상한13개를 두면 어떤 순위기라도 최소6FN이 남는다. 고정3편 전체 TP 상한26/32·동일52출력에서 F1 상한0.619048이다. 이는 비교 조건의 상한이며 mobile 모델 자체의 고정 출력 한계나 달성 가능한 예측이라는 뜻이 아니다. 사람 경계 수로 실제 예산을 조정하지 않았다.

이어 reference-granularity1에서 원본 CSV SHA와32경계를 재현하고 기존 프로토콜에 이미 명시된 exact-label-change 보조 조건을 검사했다. 인접 문구가 완전히 같은 경계는1개뿐으로 보조 분모는31개다. mobile의18TP는 그대로이고 F1은0.433735로 분모 때문에 달라진다. HSV0.409639·cached cosine0.385542 역시 mobile보다 낮아 방법 순위가 바뀌지 않았다. 동일 문구 경계를 오류로 판정하거나 사람 라벨을 수정하지 않았다. 특이한 단복수·유사 표현은 임의로 합치지 않았다. 기존7방법×3영상의 primary 매칭21건을 검산했으며 CSV3개는 그대로다. 단순 중복 라벨만으로 누락을 설명할 근거는 없고, 짧은 사건·후보 순위와 예산을 분리한 후속 검토가 필요하다.

기존 TRAIN38프레임 v1도 새 판독 없이 별도 RESEARCH revision2로 등록했다. 실제 draft ID는3baa97c6-9596-4c46-b5cf-61626d68a5a5이며 원본 cf7bec4c SHA를 보존했다. owner GET·원문 프레임·replay가 일치하고 다른 연구 소유자404, CUSTOMER/WORKER/OPS403을 확인했다. 이 원본은37.5초지만1920×920으로 media1280×720 한도를 초과한다. 연구 registry 등록은 고객 공개 허가나 media 입력 검증을 대신하지 않는다. 기존107초와 event-v2도 각각 길이·스키마 이유로 현재 고객 공개 대상이 아니다.

## 8. 한계

contextual 경계 비교는 개발영상1편이며, 저비용 대안은 사전 선택3편이다. 새AI 초안은 미검수이고 다른 모델의 같은 범위 비용·시간은 미측정이다. 과거 AGY 실제 모델은 unknown558단계이며 API 실제모델은 영수증에 gemini-3.8-flash로 기록돼 있다. provider cache counters와 최종 청구량을 혼동하지 않는다. 이 회차는 봉인 자료의 역사적 미노출을 증명하지 않으며 새로 사용하지 않았다는 범위만 보고한다.

확장 진단도 기노출3편에 불과하며 대표성·통계 유의·공식 최종 독립성을 주장하지 않는다. event-first는 같은 대화에서 기존 초안/재감사 노출을 받은 교정 회차여서 prompt만 바꾼 blind ablation이 아니다. 재료 identity의 null 구조 검증은 자연어 서술 전체의 의미 진실성을 증명하지 않는다. 고객 route와 media 원본은 별도 계약·권한을 유지하며 연구 소유자 metadata 등록은 worker의 신선한 의미 추론이나 고객 결과 교체가 아니다.

## 9. 재현

```sh
python audit.py --dataset <team-ai100-directory> --human-protocol <frozen_v3/protocol.json> --out <new-audit-result.json>
python compare_dev.py
```

compare_dev는 동일 run을 덮어쓰지 않는다. 새 반복은 새로운 run 이름·protocol을 사용한다. context_loop.py는 기존 PID25144/session5e91924c/conversation95fc41e4만 사용하고 fullyIdle와 pending 요청을 검사한다. 새 headless 모델 프로세스를 만들지 않는다.

| 항목 | 값 |
|---|---|
| 입력 해시 | 각 runs/*/protocol.json와 audit-v1.json에 SHA256 |
| 설정 파일 | runs/dev107-fixed-v1/protocol.json; runs/ac1/protocol.json |
| 결과 위치 | runs/audit-v1.json(초기감사 보존); runs/audit-v2.json(원문 영수증 대조); runs/dev107-fixed-v1/result.json; runs/ac1/ |
| 확장 결과 | runs/hsv3-fixed-v1/; runs/spatial1/; runs/ec1/; runs/bridge1/; runs/c2/; runs/transport214/ |

## 10. 정정 이력

| 날짜 | 바꾼 곳 | 이유 | 수치·판단 영향 |
|---|---|---|---|
| 10/27 | 새 TRAIN준비 입력 경로 | team LFS pointer 대신 기존 로컬 exact SHA 원본 사용 | 모델 요청 전 검사 실패, 라벨 영향 없음 |
| 10/27 | 새 run 경로 축약 | Windows260자 제한, 실패 준비 디렉터리 보존 | 모델 요청 전 준비 실패, 중복 라벨 run 없음 |
| 10/27 | event-first schema recovery | 원문 거절 보존·정확한 schema 파일 참조, 최대1교정 addendum | 추가12이미지 방문/총5bridge전송, 고유프레임38 유지 |
| 10/27 | Task218 worker 후속 분리 | 서비스 오류를 media decode 실패로 오인하던 문제 | 별도 격리 commit fd8f662,14checksPASS; Task218 소유 MR로 전달. 이 Task193 MR에 worker를 섞지 않음 |
| 10/27 | metadata publisher guard | 기존38/107장만 허용해 새35장 HTTP 전 거절 | 원문 실패·기존 source 보존;3개 exact sourceSHA/count로 제한 후 실제 RESEARCH 등록. 고객 공개·모델 호출은 아님 |
