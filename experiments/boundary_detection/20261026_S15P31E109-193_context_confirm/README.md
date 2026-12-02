# 시간 전후 대조로 오탐을 확인하는 지속 연구

사용자가 2026-10-26 07시 이후 고정 마감을 해제하고 **멈추라고 할 때까지** 다른 로컬 세션과 논의하며 연구를 이어가도록 지시했다. 연구상태는 active이며 회차완료·시도실패·예산경계·운영채택과 구분한다.

Jira [S15P31E109-193](https://ssafy.atlassian.net/browse/S15P31E109-193). 협의 원문 요지는 coordination.md, 방법 원문과 범위는 config.yaml, 현재 보고서는 [contrast_v1/report.html](runs/contrast_v1/report.html).

## 2차 가설과 결과

새 구조: permissive 차분TCN 후보→2/4/8초 전후 특징 평균/코사인/분산/대조량→작은MLP로 확인/거절. 학습22원본에서4fold OOF후보를 생성해확인기를fit하고 탐색8원본은두모델과정규화fit에서제외한다. 16조건을 고른8원본점수는개발점수다. validation16은기노출개발자료이며독립검증이아니다. 원본test4/최종평가sealed.

2차16조건 중 내부선택c014(combined/cap1/product)의 기노출 개발±3초 P0.552083/R0.658385/F1 0.600567. 기존차분기준선 P0.530343/R0.624224/F1 0.573466보다수치상높지만 precision제안목표0.60미달로운영채택보류. 짧은구간참조경계누락0.483516→0.461538. 참조는미검수AI이며사람정답정확도주장금지.

cheap/embedding/structure/combined, 양성가중1/4, 확인확률단독/단계1과곱을비교했다. descriptor+확인기의캐시기준속도와전체파일처리속도는구분한다. 새로운차분·정규화·인코더추출은이번회차에서실행하지않았다.

## 실행·재개 계약

run.py --run 새이름. 동일입력/코드로중단된run을이어갈때만 --resume을사용하며새attempt를만든다. protocol.json에실행의존source snapshot/해시·dirty-dependencies.patch·입력해시·split/노출ledger를보존한다. 다른세션191/192변경과.env는snapshot/patch에포함하지않는다.

attempts/attemptNNN/에는start.json, stage1/foldN, models/family_capN/stepNNNN.pt, trials/cNNN/result.json, end.json또는failure.json이있다. 확인기checkpoint는optimizer/RNG/step/정규화를포함한다. 실제 중단·복구 재현시험은아직미실행이며, checkpoint영수증없는파일은성공으로승격하지않는다. run.state와attempt/round종료사유를별도기록한다.

회차별안전경계1800초는연구전체종료가아니다. STOP은시도중단요청이며원자료/마지막checkpoint를보존한다. 사용자중단후에만연구목표를멈춘다. GPU복원은장치/런타임호환확인이필요하다.

## 문맥과 사용량 정정

agy/method_review_001은1차연구conversation_id를그대로재개했고criticism/다음가설을받았다. 실제모델식별자는미보고unknown, 요청gemini-3.8-flash-medium이다. API키는프로세스로넘기지않는다. 중복프레임별신규대화/직접API/RunPod없음.

**1차에서244220을실제소비합계로표현한것은정정한다.** agy usage는대화누적snapshot이므로중복합산하면안된다. 로컬axMap session-usage.mjs가누적카운터·별도cache를명시하고실제num_turns/duration/usage도누적된다. 원문불변, usage_correction.py가대화별최신값과인접snapshot차이를계산한다. cache_read는provider input/total과별도이며thinking은output부분집합이다. 정규화는비용금액측정이아니다. 자세한원문/계산/계약코드SHA는usage_correction.json을참조한다.

## 다음 전환

2차의Gemma/attention캐시의존도를낮추기위해기존MobileNet576캐시의시간대조표현을비교한다. 캐시가있어서빠른것과새영상에빠른것을분리한다. 개선미확인시사람검수자료진단·proposal누락·라벨모호성·다른모델구조가설로전환하며단순횟수/토큰증량으로연구를대신하지않는다.


2026-10-26 사용자 요청으로 연구를 중단했습니다. 최신 결과·범위·잔여 사항은 [193 최종 인계](../20261026_S15P31E109-193_human_dev/HANDOFF.md)를 참조하세요. 원본 run 영수증은 당시 상태 그대로 보존합니다.
