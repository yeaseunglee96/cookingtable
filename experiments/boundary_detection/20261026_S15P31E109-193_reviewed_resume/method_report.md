# 논문의 시간 유사도 구조를 이용해 놓친 경계를 보충할 수 있는가

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 작업 지원 Codex · 2026-10-26 · 논문 기반 제한 회차 완료, 운영 채택 전 |
| Jira | S15P31E109-193 · 대표 Story S15P31E109-31 · Epic S1 |
| 질문 | 작은 검수 fit의 학습 실패를 피해 고정 특징의 구조로 FN을 줄일 수 있는가 |
| 대상 | reviewed:true 개인 개발16편 · 302구간 · 286경계 · 짧은 경계126개 |
| 정답 성격 | B 개인 사람 검수 · human_reviewed_personal · 저자별 보존, 팀 합의 아님 |
| 평가 층 | 시간 경계 후보 위치 · 의미 분류 미측정 |
| 판독 주체 | 기존 MobileNet score + 고정576특징의 FP32 CUDA TSM · 신규 encoder 학습 없음 |
| 매칭 · 허용 오차 | 최대 개수 일대일 ±1/3/5초 · 주 지표 ±3초 · 독립 Hungarian 검산 |
| 예산 | 원본1fps 캐시16편; parser12조건; rescue12조건+기준선 fallback; 각6그룹 LOGO · 외부 판독 프레임0 |
| 기준선 · 상한 | 고정 MobileNet frozen_v3 · 원문 GEBD 숫자는 다른 데이터/특징/지표라 상한이나 동등 대조가 아님 |
| 개발 · 평가 분할 | 기노출 개발 자료 · known URL5 + unknown11편 한 그룹 · outer 제외 선택, 독립 최종평가 봉인 |
| 코드 · 자료 | HEAD6fb8d4ed 위 로컬 미커밋 작업본 · paper_phase.py/rescue_phase.py와 run protocol SHA · artifact_manifest_paper.json |
| 모델 · 비용 | 학습0 · 새 가중치 다운로드0 · API/agy/RunPod0 · 금액 미측정 |

![원문 읽기에서 보충 후보 검증까지](figures/method_flow.svg)

**그림 1.** 새 사용자 승인으로 논문을 검토하고 수행한 제한 실험이다. 개발 F1 상승이 독립 최종 성능이나 배포 승인을 뜻하지 않는다.

## 요약

쉽게 말하면: 작은 자료로 새 모델을 학습하는 대신, 기존 특징에서 시간 유사도 패턴을 찾아 놓친 경계를 보충했다. 기존 예측은 유지했고 개발16편에서 TP21개를 더 찾았지만 FP31개도 늘었다. F1은50.26→52.23%, 정밀도는약40.42%로 거의 같아 제한된 재현율 개선으로 해석한다.

## 1. 질문과 범위

이전 [학습·보정 회차](report.html)는 개선을 확인하지 못했다. 조율 -198이 사용자의 추가 논문 탐색·방법 추가 승인을 전달했고, 같은 모델 개선 질문의 후속 phase로 -193을 재사용했다. 이전 실패·원본 보고서는 수정하지 않았다. 이번에는 특징을 새로 학습하지 않고 구조를 읽는 가설을 고정했다.

## 2. 정답 자료

기존16편/302검수구간/286경계와 원래 CSV 시각·검수 mask를 유지했다. CSV/review/audit/특징 SHA와 각 reviewed:true를 run별 재확인했다. 같은 저자 export를 더 세지 않았고 unchecked나 모호한 검수 구간은0개다. 실제 영상8편은 SHA 검증, 나머지8편은 LFS pointer oid/size만 확인했다. 정확한 전체OID·원본/라벨 경로는 [첫 보고서](report.html)의2절 및 각 input_checks.json에 있다. 새 디코드나 최종평가 자료 열람은 없다.

## 3. 방법과 비교 대상

원문은 [UBoCo, Kang·Kim·Kim·Kim, CVPR2022](https://arxiv.org/html/2111.14799v2)의3.1/3.2.1/3.2.2/4.2/4.4.2를 읽었다. 논문은 TSM의 대각선 부근 대비 구조를 재귀적으로 읽는 RTP와 encoder를 학습하는 BoCo를 제시한다. 이는 **논문 주장**이며 이번 MobileNet 캐시 결과와 구분한다. 기존 저장소에는 초록을 참고한 지역 descriptor만 있었고 RTP/BoCo 재현은 하지 않았다고 명시돼 있었다.

| 후보 | 읽은 범위 · 기존 이력 | 이번 판단 |
|---|---|---|
| UBoCo · Hyolim Kang/Jinwoo Kim/Taehyun Kim/Seon Joo Kim ·2022 | 원문 선택 절과 ablation; 과거 초록 기반 응용 | 재귀 구조 파서의 제한 응용을 시험 |
| [TW-FINCH · Sarfraz 외 ·2021](https://openaccess.thecvf.com/content/CVPR2021/html/Sarfraz_Temporally-Weighted_Hierarchical_Clustering_for_Unsupervised_Action_Segmentation_CVPR_2021_paper.html) | 공식 초록·서지·코드 링크; 기존77조건 실험 이력 | 중복 파일럿이라 보류, 새 재현 아님 |
| [FlowGEBD · Gothe 외 ·2024](https://openaccess.thecvf.com/content/WACV2024/html/Gothe_Whats_in_the_Flow_Exploiting_Temporal_Motion_Cues_for_Unsupervised_WACV_2024_paper.html) | 공식 검색 초록·서지; 직접 PDF403, 방법 미검토 | flow 없는 현 캐시와 원본8편 부재로 보류 |

저자 전체·연도·원문URL·읽은 범위·판단은 [paper_candidates.json](paper_candidates.json), canonical 검토는 [논문 검토](../../../research/papers/2022_uboco/review.html)에 있다. 검증된 공식 UBoCo 구현을 가져온 것이 아니다.

아래는 **자체 응용**의 정확한 정의다. L2정규화된 MobileNet576의 cosine TSM에 sign벡터 `(+1×w,0,−1×w)`의 외적/`4w²` kernel을 대각선 합성곱한다. w는2/4/8sample(1fps), delta는0.005/0.02다. zero-padding은 계산에 쓰지만 실제 후보는 완전한 ±w 관측창이 있는 위치만 허용하고 검수 구간 support를 확인한다. 재귀 파서는 각 node에서 max−mean≥delta일 때 earliest argmax를 선택하고 좌/우를 다시 나눈다. local 대조는 같은 novelty의 전체 mean+delta를 threshold로 하며 NMS3초를 쓴다.

원문과의 차이는 fixed MobileNet/BoCo 학습0/확률 top-k 대신 결정적 argmax/전체 창 margin·support 제한/자체 finite 파라미터다. 따라서 논문 알고리즘·수치 재현으로 부르지 않는다. 신규 TSM 자체는 label-free이지만 파라미터는 개발 참조로 보정하므로 최종 pipeline은 순수 무감독이라고 부르지 않는다.

## 4. 측정 방법

phase1은 같은 신호의 local/recursive 각각6조건, 총12조건을 사전 고정했다. source group을 하나씩 제외하고 나머지 fit의 제안 P≥0.6/R≥0.4 조건 및 F1/fallback 규칙으로 선택했다. 후보 mask는 원래 mask에 parser의 전체 관측창 제약을 더하지만286참조는 계속 FN 분모에 남긴다. 미래 문맥을 쓰므로 오프라인 방식이다.

단독 파서의 낮은 recall을 본 뒤, **새 phase와 protocol을 고정**해 complementarity를 시험했다. MobileNet의 모든 예측은 유지하고3초보다 멀리 떨어진 기존 TSM 후보만 추가했다. 새 threshold를 추가하지 않고 같은12조건과 baseline fallback을 비교했다. outer를 뺀 fit에서 baseline보다 P/R이 낮지 않은 후보 중 F1이 큰 것을 선택하며, 없으면 baseline으로 돌아간다. fit 선택은 in-sample이며 outer 참조는 선택에 쓰지 않았다. 이것도 사전 독립 최종평가가 아니라 이전 결과에 노출된 개발 자료의 내부 진단이다.

## 5. 결과

| 방식 | P (%) | R (%) | F1 (%) | TP/FP/FN | FP/유효분 | 짧은 누락 (%) | 반복 수 · 범위 |
|---|---:|---:|---:|---|---:|---:|---|
| 고정 MobileNet | 40.426 | 66.434 | 50.265 | 190/280/96 | 3.819 | 47.62 | 1회 · 6그룹 LOGO |
| local_peak | 52.128 | 34.266 | 41.350 | 98/90/188 | 1.228 | 70.63 | 1회 · 6그룹 LOGO |
| recursive | 49.275 | 35.664 | 41.379 | 102/105/184 | 1.432 | 69.84 | 1회 · 6그룹 LOGO |
| MobileNet 유지+TSM 보충 | 40.421 | 73.776 | 52.228 | 211/311/75 | 4.242 | 39.68 | 1회 · 6그룹 LOGO |

rescue의 F1 증가는 1.963 percentage point, recall 7.343 point다. precision 변화는 -0.00408 point로 소폭 감소했다. FP280→311, FN96→75를 같이 보고하며 precision 향상이나 통계적 유의성을 주장하지 않는다. 짧은 누락60/126→50/126이다.

| 방식 | 허용 오차 | P/R/F1 (%) | 반복 수 · 범위 |
|---|---|---|---|
| 고정 MobileNet | ±1초 | 25.74/42.31/32.01 | 1회 · 개발16/286경계 |
| 고정 MobileNet | ±3초 | 40.43/66.43/50.26 | 1회 · 개발16/286경계 |
| 고정 MobileNet | ±5초 | 46.17/75.87/57.41 | 1회 · 개발16/286경계 |
| TSM 보충 | ±1초 | 27.20/49.65/35.15 | 1회 · 개발16/286경계 |
| TSM 보충 | ±3초 | 40.42/73.78/52.23 | 1회 · 개발16/286경계 |
| TSM 보충 | ±5초 | 44.83/81.82/57.92 | 1회 · 개발16/286경계 |

| 제외 그룹 | 선택한 보충 조건 | fit/held 편 | held P/R/F1 (%) |
|---|---|---:|---|
| unknown_source_all | recursive / w2 / δ0.02 | 5/11 | 41.87/75.76/53.93 |
| url:https://www.youtube.com/watch?v=5qbePpD4MsI | recursive / w2 / δ0.02 | 15/1 | 64.71/57.89/61.11 |
| url:https://www.youtube.com/watch?v=OsF1iIOmOUU | recursive / w2 / δ0.02 | 15/1 | 22.58/77.78/35.00 |
| url:https://www.youtube.com/watch?v=db3XAh7dIDw | recursive / w2 / δ0.02 | 15/1 | 34.48/90.91/50.00 |
| url:https://www.youtube.com/watch?v=gObtyEHrHuA | recursive / w2 / δ0.02 | 15/1 | 33.33/100.00/50.00 |
| url:https://www.youtube.com/watch?v=zsDQ1FKTFqk | local_peak / w8 / δ0.02 | 15/1 | 26.67/33.33/29.63 |

pooled micro F1은52.23%, 그룹 macro F1은 46.61%다. macro는11편 그룹과1편 그룹을 같은 비중으로 보므로 pooled와 다르다. 그룹별 개선을 보장하지 않으며 일부 단일URL 그룹은 악화했다. 학습 seed가 없는 결정적 파서1회이며 fold는 반복 seed가 아니다.

CUDA TSM/diagonal convolution48회(16편×3창) 합계 0.2971초는 캐시 load/CPU 재귀·선택/디코드/encoder/IO를 제외한다. warmup을 분리하지 않은 단일 관측이라 서비스 속도 비교로 사용하지 않는다. RTX4050/torch2.7.1+cu128·FP32/TF32 off. rescue는 저장된 후보 예측을 합쳐 새 encoder 실행이 없다.

## 6. 무엇을 놓쳤나

| 사례 | 원인 분류 | 실제 관측 · 해석 |
|---|---|---|
| 단독 local/recursive F1 약41% | 관측 안 함 | 짧은 전체 관측창·재귀 margin으로 일부 참조를 놓친다. FN188/184를 제거하지 않음 |
| rescue FP31개 추가 | 판독 오류 | TSM 후보가 행동전환 정답이라는 보장은 없음. 의미 판독 원인을 영상으로 확인한 것은 아님 |
| 작은 source-group 차이 | 기타 | 일부 단일그룹 악화, source불명11편의 비중 큼. 독립성/일반화 미확정 |
| 논문 원문 CVF403 | 기타 | UBoCo는 arXiv 대체 원문 선택 절로 확인; FlowGEBD는 초록 수준 유지 |
| 합성 검증 inline명령 구문오류 | 기타 | 첫 shell escaping 실패 후 verify_synthetic.py로 실행; benchmark run에 영향 없음 |

## 7. 다음 단계에 주는 것

현재 후보는 **개발 내부 recall/F1 증가가 관측된 연구 후보**이며 운영 승격은 보류한다. 다음은 추가 threshold 확대보다 새 FP31개/FN75개의 실제 영상 원인 확인과 source identity 정리가 우선이다. 미복원8편 원본·검수 문구의 세밀도·여러저자 일치가 필요한 범위를 분리하고, 새 개발 자료가 생기면 현 method/config를 고정한 전이 검증을 제안한다. 최종 봉인 자료로 파라미터를 고르지 않는다. 다음 회차 범위는 조율에서 판단한다.

Spring에 method_version/schema_version·phase/run parent·원문 읽기범위·예산·actual result·검산경로를 전달했다. 새 서버/DB 구현 요구나 모델 자동 배포로 해석하지 않는다. live_status.json은 이번 terminal과 마지막근거시각을 atomic 갱신한다.

## 8. 한계

개발16편은 이미 노출됐고 여러 방법/가설을 같은 자료에서 보았으므로 선택편향이 남는다. LOGO는 outer 선택 누출을 줄이지만 독립 최종 성능을 보장하지 않는다. 미상11편을 묶어도 known과의 실제 독립성은 미확인이다. fit threshold in-sample·작은6그룹·한 회차이며 confidence interval/다중탐색 보정은 없다. MobileNet 특징과 원문 ResNet/TSN은 다르고 UBoCo 학습도 없다. 논문 benchmark 숫자를 우리 초 단위 matching과 비교하지 않았다.

원본8편 byte 미검증·새 추출0·전체 RTF 미측정·checkpoint 재개 미검증·의미 분류 미측정이다. source/예측/해시를 로컬 보존했지만 커밋/push/MR·배포·Jira 완료는 하지 않았다.

## 9. 재현

같은 폴더에서 기존 CUDA Python으로 `paper_phase.py --run 새ID`, 이어 `rescue_phase.py --run 새ID`를 사용한다. 현재 rescue source는 protocol에 기록된 고정 paper_rtp_v1 부모만 읽는다. 다른 부모를 쓰려면 새 명세·source SHA를 기록한다. run ID 재사용을 거절한다. `python verify_paper.py`와 CUDA환경의 `python verify_synthetic.py`로 검사한다.

[verification_paper.json](verification_paper.json)은3방법×3허용오차×16편의 독립 Hungarian cardinality, 그룹분리, baseline 예측 유지, fit P/R 조건을 검사해 PASS했다. [synthetic_rtp_verification.json](synthetic_rtp_verification.json)은 constant 특징의0경계/직교 단일전환의1경계(1sample이내)를 w2/4/8에서 확인했다. 합성 신호 검증은 영상 품질 검증이 아니다. protocol/source/예측/재귀 trace/input checks는 [artifact_manifest_paper.json](artifact_manifest_paper.json)에 SHA로 고정했다.

## 10. 정정 이력

| 날짜 | 변경 | 이유 · 영향 |
|---|---|---|
| 2026-10-26 | 논문 기반 phase 추가 | 새 사용자 승인으로 진행, 초기 실패 보고서/summary 보존 |
| 2026-10-26 | 초록 응용과 RTP형 파서 구분 | 선택 본문 읽기와 자체 응용 범위를 명시, 재현 주장 없음 |
| 2026-10-26 | 단독 실패 뒤 별도 rescue protocol | 기존예측 유지·보충 가설을 새 phase로 제한, 과거결과 보존 |
| 2026-10-26 | F1 증가와 precision/FP 차이 함께 보고 | precision 향상·독립평가·승격으로 확대 해석하지 않음 |
