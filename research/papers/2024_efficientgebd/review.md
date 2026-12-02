# EfficientGEBD의 시간 표현을 현재 오탐 개선에 어떻게 연결할까

| 항목 | 내용 |
|---|---|
| 작성 · 상태 | 장효준 지원 Codex ·2026-10-26 · 선행 검토 확인 후 선택 절 후속 검토 |
| Jira | S15P31E109-193 · 대표 Story -31 · Epic S1; 선행검토 -101 |
| 질문 | 이미지 특징 proxy gate가 실패한 뒤 다른 표현을 시험할 근거가 있는가 |
| 대상 | EfficientGEBD 선택 본문절과 로컬 개발16편 gate진단 |
| 정답 성격 | B 개인 사람 검수 ·human_reviewed_personal; 원논문 참조와 별도 |
| 평가 층 | 시간 경계; 논문주장·해석·로컬실측분리 |
| 판독 주체 | 고정 MobileNet 특징과자체gate; 원문모델 미실행 |
| 매칭 · 허용 오차 | 로컬 최대개수1:1±1/3/5초; 원문 상대거리와다름 |
| 예산 | 원문선택절검토/로컬6gate×6fold; 유료호출0 |
| 기준선 · 상한 | 무gate 보충; 원문수치우리상한아님 |
| 개발 · 평가 분할 | 기노출개발16 LOGO,최종평가봉인 |
| 코드 · 자료 | ../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/case_report.html 및protocol/source SHA;로컬미커밋 |

![사례에서표현가설까지](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/figures/case_flow.svg)

그림1. 원문모델도가아니라이번로컬사례진단과가설전환흐름이다.

## 요약

쉽게 말하면: 원문은 시간 차분과appearance의결합,영상영역표현의필요성을논의한다. 우리지속성proxy gate는개선조건을통과하지못했으므로threshold확대대신다른사전학습표현의한정비교를다음가설로삼았다. 원문실측을재현한것은아니다.

## 1. 질문과 범위

Ziwei Zheng, Zechuan Zhang, Yulin Wang, Shiji Song, Gao Huang, Le Yang. Rethinking the Architecture Design for Efficient Generic Event Boundary Detection. ACM MM2024. [원문](https://arxiv.org/html/2407.12622v1), [공식코드](https://github.com/Ziwei-Zheng/EfficientGEBD).이번에는초록/2.1학습설정/2.2.2/2.2.3/선택2.3을읽었고공식모델을실행하지않았다. 기존 [선행검토](../efficient_gebd_compressed/review.md)는보존했다.

## 2. 정답 자료

논문의Kinetics-GEBD/TAPOS와로컬사람개발16편은다르다.우리참조는개별reviewed:true302구간의286경계다. 원문지표/분할/속도를우리초단위매칭이나노트북속도로바꾸어표시하지않는다.

## 3. 방법과 비교 대상

원문은시간차분과원래appearance를사용하는DiffMixer,global-local결합,이미지backbone의시간모델링한계를검토한다.우리는그동기만참고한차분활동/지연embedding gate를시험했으며원문학습architecture재현이아니다. 영상backbone R3D18도CSN기반원문모델과다른후속실험이다.

## 4. 측정 방법

로컬gate는기존예측유지/추가후보만filter,6규칙/6sourcefold,fit-onlyquantile/P+2pp및recall제약을고정했다.outer점수로재선택하지않았다.미래±6초offline조건이다.

## 5. 결과

| 자체실험 | P/R/F1±3초 (%) | 반복 수 · 범위 |
|---|---|---|
|무gate부모|40.421/73.776/52.228|1회·개발16|
|사전선택gate절차|40.421/73.776/52.228|6fold모두무gatefallback|

원문결과가아니며gate개선도아니다. 자세한모든규칙의점수·관찰이미지는 [로컬사례보고서](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/case_report.html)에있다.

## 6. 무엇을 놓쳤나

원인분류기타:표현·학습자료·시각모달리티가달라우리gate실패로EfficientGEBD를반증할수없다.판독오류:정지화면에서젓기시작이실제참조전환/넓은라벨내부모두에나타났다.부분관측을전체실패원인으로확정하지않는다.

## 7. 다음 단계에 주는 것

새가설은사전학습영상표현대동일RGB창2D표현의가용8편한정비교다.각각의모델·샘플링·crop·사전학습차이를기록하고puretemporal효과라고단정하지않는다.다운로드/추출/모델smoke와품질완료는별도상태다.

## 8. 한계

선택절검토이고공식코드/전체부록검증이아니다.로컬case22/110은assistant관찰이며humanreference를늘리지않는다. 최종평가·운영채택은없다.

## 9. 재현

[gate검산](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/verification_gate.json), [manifest](../../../experiments/boundary_detection/20261026_S15P31E109-193_reviewed_resume/artifact_manifest_case.json)에소스/결과/원본시각관찰을연결했다.원문재현환경을구축한것은아니다.

## 10. 정정 이력

2026-10-26:기존-101검토를확인한후현재gate사례와후속표현가설을연결해작성했다. 이전초록검토와이번읽은절을구분하고원문수치를새실측으로복사하지않았다.
