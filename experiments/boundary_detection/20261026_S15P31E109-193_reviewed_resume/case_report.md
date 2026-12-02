# 실제 오탐을 보고 지속성 gate로 정밀도를 높일 수 있는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 사례·gate 회차 완료, 가설 미지지 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1 |
| 질문 | 보충 오탐의 일부를 지속 상태·활동 변화 신호로 거를 수 있는가 |
| 대상 | 기존 개발16편 ·302 reviewed:true 구간 ·286경계; 원본가용8편22사례110정지화면 |
| 정답 성격 | B 개인 사람 검수 ·human_reviewed_personal; 에이전트 시각 관찰은 별도 진단이며 사람 정답 아님 |
| 평가 층 | 시간 경계 위치와 수치 매칭 변화 · 영상 원인 표본 관찰 |
| 판독 주체 | 기존 고정 MobileNet+TSM 보충; 새 gate는 고정 특징의 자체 규칙; 정지화면은 assistant 시각 관찰 |
| 매칭 · 허용 오차 | 기존 최대개수 일대일±1/3/5초, 주 지표±3초 · Hungarian 검산 |
| 예산 | 영상당 첫 추가미매칭2/추가매칭1/FN1 사례,각5frame; gate6조건×6fold; 외부 판독0/학습0 |
| 기준선 · 상한 | 무gate 보충 F1 52.228%; 새 gate의 조건미충족 fallback은 이 부모 그대로 |
| 개발 · 평가 분할 | 이미 노출된 개발16; known5/unknown11편 한그룹 LOGO; fit에서만 quantile/선택; 최종 봉인 |
| 코드 · 자료 | 로컬 미커밋 작업본; case_diagnostic.py/persistence_gate.py와 source snapshots·protocol SHA; artifact_manifest_case.json |
| 모델 · 비용 | API/agy/RunPod0 ·새 라벨학습0 ·실제 원본 byte8/포인터8 구분 |

![매칭과 실제 사례를 나눠 보는 흐름](figures/case_flow.svg)

**그림1.** 영상 관찰은22사례110정지화면에 한하며 연속 영상이나 미복원8편의 내용 검증이 아니다.

## 요약

쉽게 말하면: FP가31개 늘었다는 숫자는 새로 생긴 오탐31개 목록과 같지 않았다. 가용 원본의 작은 표본을 보고 일시 움직임을 거르는 규칙을6개 시험했지만, fit 조건을 통과한 규칙이 없어 기존 무gate 결과를 유지했다. gate가 성능을 높였다고 해석하지 않고 다른 영상 표현 가설로 전환한다.

## 1. 질문과 범위

지속 자동개선 지시로 [이전 보충 회차](method_report.html) 이후 새 진단을 시작했다. 원본·개별 체크박스·CSV·기존 run을 수정하지 않았다. 실제 화면의 일부가 원인 가설을 뒷받침할 수 있는지 점검하고 사전 고정한6조건만 평가했다. 실패한 가설의 임계값을 계속 늘리지 않았다.

## 2. 정답 자료

302구간의 개별 reviewed:true·CSV/review/audit/특징SHA·mask를 다시 확인했다. 실제 byte가 없는8개 포인터 원본을 일괄 내려받지 않았고 그 영상 내용의 원인은 unknown이다. 포인터 상태와 출처 미상은 서로 다른 속성이다. 라벨이 있는16편과 실제 byte가 있는8편은 구분한다. 원본가용 그룹8편에서도 일부 정지화면만 보았으며22사례 중 case004/005는 같은 영상·10초 부근을 서로 다른 매칭 진단으로 다시 보여준다. 고유 영상/시각 조합은21개이므로 독립22annotation으로 세지 않는다.

## 3. 방법과 비교 대상

순증 TP21/FP31과52추가 예측을 분리했다. 추가22개가 매칭,30개가 미매칭이며 기존 예측1개가 새 미매칭으로 재배정됐다. maximum-cardinality greedy가 어느 가까운 참조를 짝짓느냐가 달라질 수 있어 added-matched22와 새로 복구한 reference21은 다르다.

영상별 첫 added-unmatched2/added-matched1/remaining-FN1을 고정해 각±4/±2/0초 다섯 장을 추출했다. requested time과 OpenCV reported position을 따로 남겼다. 최대 차이는0.014734초이지만 디코더 보고값과 요청값의 차이이며 정확한 원본 PTS 독립 검증을 뜻하지 않는다. clipedge에서는 요청이 clamp돼 중복 장이 있을 수 있다.

[EfficientGEBD 원문](https://arxiv.org/html/2407.12622v1)의2.2.2/2.2.3은 시간 차분과 appearance 정보를 함께 다루는 동기를, [FlowGEBD 원문](https://arxiv.org/html/2404.18935v1)의3.2/3.3은 광류 기반 움직임과 후보 결합의 근거를 제공한다. 이들은 논문 주장이다. 우리 신호는 광류가 아닌45차분의 L2크기 proxy이며 DiffMixer/FlowGEBD 재현이 아니다. 기존 [선행 검토](../../../research/papers/efficient_gebd_compressed/review.md)를 중복 확인했고 이번 선택 절의 시각사례와 연결한 [후속 검토](../../../research/papers/2024_efficientgebd/review.html)를 남겼다.

자체 gate는 t−6..t−3초와 t+3..t+6초의 mean embedding cosine거리, median 차분활동의 절대 변화/합을 쓴다. 각구간 최소3관측과 전체12초 검수coverage가 필요하다. persistence quantile25/50/75, motion50/75, 둘중하나50의6개다. thresholds는 outer-fit 추가후보만으로 계산한다. 원래MobileNet 예측은 전부 보존하고 rescue 추가 후보에만 gate를 적용한다.

## 4. 측정 방법

outer별로 그 그룹을 제외해 정한 부모 parser조건을 동일fit/held에 다시 적용했다. 다른outer의 OOF fit예측을 섞어 outer정보가 돌아오게 하지 않았다. fitP가 무gatefitP보다2pp이상 높고 fitR이 fixedMobilefitR 이상인 규칙 중 precision/F1/recall/고정순서로 고른다. 조건이 없으면 무gate부모로 fallback한다. outer점수를 보고 선택을 바꾸지 않았다.

사전 반증 조건은 pooled held P가 무gate보다2pp 이상 높고 R이 기존fixedMobile 이상일 때만 가설을 지지하는 것이다.286경계와 짧은경계126개를 모두 유지한다. gate는 미래6초와 계산시간이 더 필요한 offline 방식이며 스트리밍 지연을 보장하지 않는다.

## 5. 결과

| 범위 | 편 | 추가예측 | 추가매칭/미매칭 | 기존예측 미매칭 전환 | 새 참조복구 | 남은 FN |
|---|---:|---:|---|---:|---:|---:|
| hydrated |8|29|15/14|1|14|52|
| cache_only |8|23|7/16|0|7|23|

전체52추가/22매칭/30미매칭,기존1개 재배정,새 참조21복구,FN75다. 더 구체적인 OID·라벨·시각은 accounting.json에 보존했다.

| gate정책(고정조건 전체) | P (%) | R (%) | F1 (%) | TP/FP/FN | 반복 수 · 범위 |
|---|---:|---:|---:|---|---|
| 무gate 부모 |40.42|73.78|52.23|211/311/75|1회 ·6그룹; 선택 전 결과 보존|
| persistence q0.25 |40.23|72.03|51.63|206/306/80|1회 ·6그룹; 선택 전 결과 보존|
| persistence q0.5 |41.04|72.03|52.28|206/296/80|1회 ·6그룹; 선택 전 결과 보존|
| persistence q0.75 |41.14|70.63|51.99|202/289/84|1회 ·6그룹; 선택 전 결과 보존|
| motion q0.5 |40.79|72.03|52.09|206/299/80|1회 ·6그룹; 선택 전 결과 보존|
| motion q0.75 |40.64|71.33|51.78|204/298/82|1회 ·6그룹; 선택 전 결과 보존|
| either q0.5 |41.10|73.43|52.70|210/301/76|1회 ·6그룹; 선택 전 결과 보존|

위 held 전체정책 점수 중 좋아 보이는 하나를 사후 선택하지 않았다. 사전 선택 절차는6fold 모두 feasible0이라 부모를 반환했고 최종211/311/75,P40.421/R73.776/F52.228%,짧은누락50/126으로 부모와 동일하다. 이는 **gate 개선이 아니다**. 일부 고정gate의 pooledF1이 미세하게 달라도 사전 fit조건을 통과한 선택결과가 아니며 통계적 유의를 측정하지 않았다.

| 제외그룹 | fit/held 편 | 부모fitP (%) | 필요한 최소fitR (%) | feasible/규칙 | 실제 선택 |
|---|---:|---:|---:|---|---|
|unknown_source_all|5/11|36.36|56.36|0/6|무gate 부모|
|url:https://www.youtube.com/watch?v=5qbePpD4MsI|15/1|39.92|68.16|0/6|무gate 부모|
|url:https://www.youtube.com/watch?v=OsF1iIOmOUU|15/1|41.85|66.43|0/6|무gate 부모|
|url:https://www.youtube.com/watch?v=db3XAh7dIDw|15/1|41.08|65.82|0/6|무gate 부모|
|url:https://www.youtube.com/watch?v=gObtyEHrHuA|15/1|40.89|65.96|0/6|무gate 부모|
|url:https://www.youtube.com/watch?v=zsDQ1FKTFqk|15/1|41.14|67.88|0/6|무gate 부모|

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 관측과 해석 경계 |
|---|---|---|
| case002/003/006/017/020 | 판독 오류 | 같은 넓은 검수구간 안에서 젓거나 음식배치가 변한다. 이 표본에서만 관측한 것이며 모든FP 원인으로 확대하지 않음 |
| case014 대 case016 | 정답 모호 | 둘 다 주걱이 들어와 젓기 시작처럼 보이지만 하나는참조전환,하나는긴라벨내부다.5장만으로 라벨오류를 확정/수정하지 않음 |
| case004/005 | 매칭 규칙 |10.01초 추가예측이 matched이면서10초reference가FN일 수 있다. 인접한5/8/10초에대한1:1배정과 의미판독을 분리 |
| case012 | 관측 안 함 | 검수 Adding sauce 부근이지만 다섯 장에서 투입 순간을 확정 못함 |
| case009/010/022 | 신호 무반응 | 화구제어/짧은기름·계란단계가 보이지만1fps와참조세밀도의한계 가설; 연속내용 원인확정 아님 |
| gate 전fold fallback | 기타 | 지연신호가 거른TP와FP가 섞이고fit의P/R조건 미충족. opticalflow/학습모델 성능을 반증한 것은 아님 |

## 7. 다음 단계에 주는 것

같은 지속성 임계값을 더 늘리는 안은 기각한다. 작은검수head 재학습도 앞선 과적합 근거가 있어 즉시 반복하지 않는다. 다음 비교가설은 이미지 한장의 특징에 단순 시간규칙을 얹는 대신, 사전학습된 영상표현이 움직임과appearance를 함께 구별하는지 확인하는 것이다. 원문 EfficientGEBD의video-domain 동기와 연결하되 다른 R3D18을 쓰므로 재현이라고 부르지 않는다.

가용8편만 별도 고정해 동일8편baseline/rescue를 다시 계산하고, 같은 RGB clip의2D 평균표현 대조를 둔다.16편점수·1fps캐시 비용과 섞지 않는다. 실제 smoke와 실패/새run의 범위는 video_encoder_smoke_v1 및 video_compare_v1/v2 protocol/source에서 확인한다. 최종자료·라벨·체크는 그대로다.

Spring에는 frame_exported와 agent_visual_reviewed를 다른 receipt로 전달했다. 원본 completion.visualfalse는 당시 export상태로 보존하고 후속 시각관찰22/110 event로 연결했다. fallback의명시ID가과거protocol에없었던점은 unknown으로두고 fallback_lineage_addendum에사후해석/부모hash/기록시각을남겼다. 새 DB컬럼 필요성을 주장하지 않았다.

## 8. 한계

22사례110정지화면·고유21시각이고 연속영상/8포인터영상은 확인하지 않았다.시각관찰은assistant 추정이며 human_reviewed 참조가 아니다. source미상11편의실제독립성·known간중복도미확인이다.기노출개발에여러가설을썼고fit선택은in-sample이라독립일반화·채택·유의성을주장하지않는다.

원래1fps입력·참조문구세밀도·근접경계배정·새gate의±6초 문맥이 결과에 함께 작용한다.프레임몇장으로 모델전체의실패원인이나라벨오류를단정하지않는다.커밋pushMR·운영승격·최종평가·전체복구검증은없다.

## 9. 재현

기존CUDA환경에서 case_diagnostic.py에새runID를주면export를만든다. record_visual_review.py의관찰은현재22개이미지에대한기록이며새export를사람검수처럼자동승격하지않는다. persistence_gate.py는고정부모/관찰해시를기록하고동일ID를거절한다. verify_gate.py는Hungarian으로7옵션×6fold의fit/held×3tol,fitquantile 재계산·그룹분리·fallback·22이미지hash를PASS했다. verify_gate_signal.py는상수/지속변화/center transient/활동변화/clipedge/annotationgap의합성6조건을PASS했다.이는실제영상품질이나논문재현검증을대신하지않는다.

정확한근거는 [visual_review.json](runs/case_diagnostic_v1/visual_review.json), [verification_gate.json](verification_gate.json), [artifact_manifest_case.json](artifact_manifest_case.json)이다.

## 10. 정정 이력

| 날짜 | 변경 | 이유·영향 |
|---|---|---|
|2026-10-26|순증과추가예측/배정변화분리|FP+31을31개새예측으로잘못해석하지않음|
|2026-10-26|22사례export와assistant시각관찰별도영수증|체크플래그·원본completion불변|
|2026-10-26|사후fallback lineage addendum|당시없던ID를실행시점필드로소급하지않음|
|2026-10-26|6규칙미지지후표현가설전환|outer최상위재선택·같은threshold무의미확대안함|

### 사례 전체의 식별자

| 사례 | 전체 OID | 종류·시각 | 사람 검수 JSON 경로 |
|---|---|---|---|
|case001|sha256:03c4a9ca683fe81a4134a6f30a52eacab1e8b9c3b0543f8ee93acfcf7b6db86a|remaining_fn 9.000s|Dataset/annotations/sha256-03c4a9ca683f/labels_고지혁.json|
|case002|sha256:07562391322b05b4b5fa0be99a7f5dd8de5cfcc41a1e0a1d72859c752d010b0f|added_unmatched 227.027s|Dataset/annotations/sha256-07562391322b/labels_진미리.json|
|case003|sha256:07562391322b05b4b5fa0be99a7f5dd8de5cfcc41a1e0a1d72859c752d010b0f|added_unmatched 230.030s|Dataset/annotations/sha256-07562391322b/labels_진미리.json|
|case004|sha256:07562391322b05b4b5fa0be99a7f5dd8de5cfcc41a1e0a1d72859c752d010b0f|added_matched 10.010s|Dataset/annotations/sha256-07562391322b/labels_진미리.json|
|case005|sha256:07562391322b05b4b5fa0be99a7f5dd8de5cfcc41a1e0a1d72859c752d010b0f|remaining_fn 10.000s|Dataset/annotations/sha256-07562391322b/labels_진미리.json|
|case006|sha256:237df28acd313e676c74de0d16fd33226ba29ac8ab1727f1118c146d19151152|added_unmatched 283.016s|Dataset/annotations/sha256-237df28acd31/labels_진미리.json|
|case007|sha256:237df28acd313e676c74de0d16fd33226ba29ac8ab1727f1118c146d19151152|added_unmatched 304.004s|Dataset/annotations/sha256-237df28acd31/labels_진미리.json|
|case008|sha256:237df28acd313e676c74de0d16fd33226ba29ac8ab1727f1118c146d19151152|added_matched 146.013s|Dataset/annotations/sha256-237df28acd31/labels_진미리.json|
|case009|sha256:237df28acd313e676c74de0d16fd33226ba29ac8ab1727f1118c146d19151152|remaining_fn 1.000s|Dataset/annotations/sha256-237df28acd31/labels_진미리.json|
|case010|sha256:42eb79bb7b8dfce838c662cf5adc4da21905272e0bd9e94b31c6c7f0e5d1d503|remaining_fn 3.000s|Dataset/annotations/sha256-42eb79bb7b8d/labels_진미리.json|
|case011|sha256:a4662d08597e50899023956edbc257d29e84ec06aaed7b4ede75aa18a6ccec28|added_unmatched 190.023s|Dataset/annotations/sha256-a4662d08597e/labels_진미리.json|
|case012|sha256:a4662d08597e50899023956edbc257d29e84ec06aaed7b4ede75aa18a6ccec28|added_matched 184.017s|Dataset/annotations/sha256-a4662d08597e/labels_진미리.json|
|case013|sha256:a4662d08597e50899023956edbc257d29e84ec06aaed7b4ede75aa18a6ccec28|remaining_fn 7.340s|Dataset/annotations/sha256-a4662d08597e/labels_진미리.json|
|case014|sha256:ae125f5dd5b32f1aa21948581ccab38826c860652cd6a1b67954f1b757b630d9|added_matched 265.031s|Dataset/annotations/sha256-ae125f5dd5b3/labels_진미리.json|
|case015|sha256:ae125f5dd5b32f1aa21948581ccab38826c860652cd6a1b67954f1b757b630d9|remaining_fn 102.046s|Dataset/annotations/sha256-ae125f5dd5b3/labels_진미리.json|
|case016|sha256:d9d173a08b13c39eefcc5441db23bf0e38eb29ee893da8de2ef88d64a8d04717|added_unmatched 78.011s|Dataset/annotations/sha256-d9d173a08b13/labels_진미리.json|
|case017|sha256:d9d173a08b13c39eefcc5441db23bf0e38eb29ee893da8de2ef88d64a8d04717|added_unmatched 180.013s|Dataset/annotations/sha256-d9d173a08b13/labels_진미리.json|
|case018|sha256:d9d173a08b13c39eefcc5441db23bf0e38eb29ee893da8de2ef88d64a8d04717|added_matched 52.019s|Dataset/annotations/sha256-d9d173a08b13/labels_진미리.json|
|case019|sha256:d9d173a08b13c39eefcc5441db23bf0e38eb29ee893da8de2ef88d64a8d04717|remaining_fn 7.000s|Dataset/annotations/sha256-d9d173a08b13/labels_진미리.json|
|case020|sha256:dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46|added_unmatched 46.000s|Dataset/annotations/sha256-dccab305e722/labels_진미리.json|
|case021|sha256:dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46|added_matched 67.000s|Dataset/annotations/sha256-dccab305e722/labels_진미리.json|
|case022|sha256:dccab305e72263ca36ae199678d724c01479f15d16bdd54a573a3b112bdd0f46|remaining_fn 7.000s|Dataset/annotations/sha256-dccab305e722/labels_진미리.json|

### 본 에이전트가 확인한 정지화면과 관찰

왼쪽부터 requested t−4/−2/0/+2/+4초다.각캡션은당시관찰이며영상전체원인/사람검수추가가아니다.

### case001 · remaining_fn · 9.000초

![case001의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case001.jpg)

빈 웍에 기름병이 들어오고 이후 바닥 기름 고임과 웍을 들어 기울이는 모습이 보인다. FN9초는 라벨의 Adding oil→Heating the oiled wok 경계다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case001.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case002 · added_unmatched · 227.027초

![case002의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case002.jpg)

전후 다섯 장 모두 같은 팬의 고기·채소를 주걱으로 뒤섞는다. 검수 라벨은195–238.954초 하나의 Cooking beef and vegetables 구간이다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case002.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case003 · added_unmatched · 230.030초

![case003의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case003.jpg)

동일 팬·재료를 주걱으로 계속 뒤섞고 음식 배치가 달라진다. case002와 같은 넓은 검수 구간 안이다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case003.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case004 · added_matched · 10.010초

![case004의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case004.jpg)

기름병이 두 번째 장에서 팬 위로 들어오고 이후 팬 바닥에 기름이 남는다. 추가 예측10.01초의 화면이다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case004.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case005 · remaining_fn · 10.000초

![case005의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case005.jpg)

case004와 같은 시각·영상이다. 영상상의 기름 상태 변화는 보이지만 FN10초가 남는 이유는 가까운5/8/10초 참조들의 매칭 배정을 따로 확인해야 한다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case005.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case006 · added_unmatched · 283.016초

![case006의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case006.jpg)

주걱이 이미 팬 위에 있는 상태에서 파스타를 다시 젓고 들어 올리는 모습이다. 검수 Mixing ingredients 구간 내부의283초다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case006.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case007 · added_unmatched · 304.004초

![case007의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case007.jpg)

처음 세 장은 파스타가 팬에 있고 뒤의 두 장은 주걱으로 크게 젓는다. 검수 Cooking pasta in sauce 구간 내부이므로 시각적 움직임 시작을 별도 정답으로 추가하지 않는다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case007.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case008 · added_matched · 146.013초

![case008의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case008.jpg)

가운데 장에서 파스타가 소스 위에 새로 쌓이고 이후에도 남는다. 검수 Adding pasta→Cooking pasta with sauce 부근이다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case008.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case009 · remaining_fn · 1.000초

![case009의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case009.jpg)

빈 팬 상태가 유지되고 가운데 장에 손이 화구 손잡이 쪽으로 들어온다. 원본 시작 가까이1초 경계이며 clamp로 전후 요청시각이 중복될 수 있다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case009.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case010 · remaining_fn · 3.000초

![case010의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case010.jpg)

빈 팬·화구와 손의 제어 동작이 보이고 마지막 장에 기름병이 들어온다. 전체 장면 내용이 크게 바뀌지 않는 초기 미세 단계다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case010.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case011 · added_unmatched · 190.023초

![case011의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case011.jpg)

같은 냄비·어묵/재료가 보이며 뒤의 장에서 주걱이 들어와 움직인다. 다섯 장만으로 소스가 실제 들어오는 순간은 확정하지 못한다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case011.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case012 · added_matched · 184.017초

![case012의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case012.jpg)

화구 불꽃 크기가 전후 달라지고 재료 배치는 유사하며 주걱이 뒤에 들어온다. 검수 Adding sauce 경계지만 소스 투입을 이 표본만으로 확정하지 않는다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case012.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case013 · remaining_fn · 7.340초

![case013의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case013.jpg)

팬 위로 기름병이 들어오고 이후 바닥에 기름이 퍼져 있다. 초기 Adding oil 경계의 세밀한 동작이 보인다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case013.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case014 · added_matched · 265.031초

![case014의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case014.jpg)

처음에는 크림색 음식이 놓인 팬이 있고 이후 주걱이 들어와 젓는다. 검수 Leaving to cook→Mixing ingredients 부근의 동작 시작이다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case014.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case015 · remaining_fn · 102.046초

![case015의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case015.jpg)

팬의 햄·양파 등은 이미 놓여 있고 가운데부터 주걱이 들어와 뒤섞는다. 검수 Adding ingredients→Cooking ingredients 부근이며 추가 재료가 들어오는 모습은 이 표본에서 보이지 않는다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case015.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case016 · added_unmatched · 78.011초

![case016의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case016.jpg)

처음 두 장은 재료가 놓인 팬이고 가운데부터 주걱이 들어와 움직인다. 검수 Leaving to cook의55–124초 구간 안이라 행동 시작처럼 보여도 정답 경계로 수정하지 않는다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case016.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case017 · added_unmatched · 180.013초

![case017의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case017.jpg)

전후 모두 주걱으로 파스타를 젓고 재료를 섞는다. 검수 Cooking pasta의 긴 구간 내부다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case017.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case018 · added_matched · 52.019초

![case018의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case018.jpg)

가운데부터 햄/베이컨으로 보이는 조각과 손이 들어오고 이후 팬에 재료가 더 남는다. 재료 종류는 이미지 추정이며 검수 문구를 바꾸지 않는다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case018.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case019 · remaining_fn · 7.000초

![case019의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case019.jpg)

팬 위로 기름병이 들어오고 이후 기름 고임이 보인다. 참조7초는 초기 Adding oil 시작 부근이다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case019.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case020 · added_unmatched · 46.000초

![case020의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case020.jpg)

전후 계란과 주걱이 있고 노른자를 깨며 계란 형태가 달라진다. 검수 Cooking eggs의32–65초 내부다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case020.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case021 · added_matched · 67.000초

![case021의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case021.jpg)

가운데 장에 여러 색의 작은 채소 조각이 새로 들어와 이후 계란과 섞여 남는다. 짧은 투입/조리 경계들이65/67/68/69초로 인접한다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case021.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.

### case022 · remaining_fn · 7.000초

![case022의 요청시각 -4/-2/0/+2/+4초](runs/case_diagnostic_v1/frames/case022.jpg)

계란을 팬에 넣고 조리하는 연속 모습이 보인다. 검수 문구 Cooking eggs/Cooking egg와 짧은 투입 구간이 인접하지만 이를 근거로 체크나 경계를 바꾸지 않는다.

[큰 이미지 원본](runs/case_diagnostic_v1/frames/case022.jpg). 요청·OpenCV반환시각/전체OID·라벨·이미지SHA는 cases.json에 있다.
