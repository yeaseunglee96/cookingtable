# UBoCo의 재귀 유사도 파서를 현재 경계 검출에 어떻게 응용할까

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 선택 절 검토·자체 응용 완료 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1 |
| 질문 | 학습이 작은 fit에 과적합할 때 TSM 구조 파서가 보완 가능한가 |
| 대상 | UBoCo 선택 본문 절 · 자체 응용 개발16편 |
| 정답 성격 | B 개인 사람 검수 · human_reviewed_personal · 원논문 데이터와 구분 |
| 평가 층 | 시간 경계 위치 · 논문 주장과 자체 응용 실측 분리 |
| 판독 주체 | 고정 MobileNet 특징과 자체 TSM 파서 |
| 매칭 · 허용 오차 | 자체 실험 ±1/3/5초 최대개수 일대일; 원논문 상대거리 지표와 다름 |
| 예산 | 논문 원문 선택 절 검토 · 파서12조건/보충12조건 · 유료 모델0 |
| 기준선 · 상한 | 저장소 고정 MobileNet · 논문 수치를 우리 실험 상한으로 사용하지 않음 |
| 개발 · 평가 분할 | 자체 실험은 기노출 개발16편 LOGO · 독립 최종평가 봉인 |
| 코드 · 자료 | ../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/method_report.html 및 run protocol/source SHA · 로컬 미커밋 |

![논문 검토와 응용의 구분](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/figures/method_flow.svg)

그림 1. 원문 내용을 그대로 재현한 도식이 아니라 이번 자체 응용의 실행 흐름이다.

## 요약

쉽게 말하면: 논문에서 시간 유사도 구조를 재귀적으로 읽는 생각을 확인하고 기존 MobileNet 특징에 제한적으로 응용했다. 단독 파서는 기존 확인기를 넘지 못했고, 기존 예측을 유지하며 보충한 개발 실험에서 F1이50.26→52.23%로 올랐다. 독립 일반화나 논문 재현 결과가 아니다.

## 1. 질문과 범위

Hyolim Kang, Jinwoo Kim, Taehyun Kim, Seon Joo Kim. UBoCo: Unsupervised Boundary Contrastive Learning for Generic Event Boundary Detection. CVPR2022. [원문](https://arxiv.org/html/2111.14799v2), [학회 서지](https://openaccess.thecvf.com/content/CVPR2022/html/Kang_UBoCo_Unsupervised_Boundary_Contrastive_Learning_for_Generic_Event_Boundary_Detection_CVPR_2022_paper.html). 읽은 범위는 초록/3.1/3.2.1/3.2.2/4.2/4.4.2다. 보충자료 전체·검증된 공식코드는 확인하지 않았다.

## 2. 정답 자료

원논문 GEBD와 자체 사람검수 개발16편은 별개다. 원문 지표를 우리 초단위 경계 지표와 동등 비교하지 않는다. 개별 reviewed:true302구간과286경계를 사용한 자체 실험의 원본/라벨 해시는 연결 보고서에 있다.

## 3. 방법과 비교 대상

논문은 시간 유사도 행렬을 RTP로 재귀 파싱하고 BoCo로 encoder를 학습한다. 자체 응용은 MobileNet 고정 캐시·학습0·결정적 argmax·전체창 margin 제약을 사용한다. 보충 규칙은 자체 가설이며 원논문 방법이라고 부르지 않는다. 과거 저장소 초록기반 지역 descriptor와도 구분한다.

## 4. 측정 방법

자체 실험은 known URL5그룹/unknown11편 한그룹 LOGO이며 fit에서만 설정을 고른다. 전체286참조와 FP/FN·짧은 경계 누락을 유지한다. 자세한 설정·동률규칙·원문차이는 [실험 보고서](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/method_report.html)에 있다.

## 5. 결과

| 자체 응용 | P/R/F1 ±3초 (%) | 반복 수 · 범위 |
|---|---|---|
| 고정 MobileNet |40.426/66.434/50.265|1회 · 개발16|
| 재귀 파서 단독 |49.275/35.664/41.379|1회 ·6그룹 LOGO|
| 기존예측 유지+TSM 보충 |40.421/73.776/52.228|1회 ·6그룹 LOGO|

## 6. 무엇을 놓쳤나

원인 분류 기타: 파서와 encoder·데이터가 원문과 달라 논문 재현이 아니다. 판독 오류: 보충으로 TP21개와 FP31개가 모두 증가했다. 출처 미상·기노출 개발 선택편향을 유지한다.

## 7. 다음 단계에 주는 것

S1 후보 보충 연구로 제한한다. 새 FP/FN의 영상 원인 확인과 source identity 정리를 다음 가설로 제안하며 운영 채택은 보류한다. Spring/조율에 원본 경로·method_version·검증 scope를 전달했다.

## 8. 한계

선택 절 검토이며 전체 논문/공식코드 검증이 아니다. BoCo 학습·원문 결과 재현·독립 최종평가·운영 배포를 하지 않았다. 검토자의 해석과 팀 채택을 분리한다.

## 9. 재현

[artifact manifest](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/artifact_manifest_paper.json)와 [독립검산](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/verification_paper.json)을 연결한다. 이 검토는 source를 요약하고 자체 응용 증거를 안내하며 새 run을 실행하지 않는다.

## 10. 정정 이력

2026-10-26: 기존 초록 기반 응용과 이번 본문 선택 절 검토·새 파서 실험을 분리해 작성했다. 미확인 공식코드/독립성은 확인됐다고 표시하지 않았다.
