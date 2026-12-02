# 비디오 요약 평가 편향 · 검토

Jira: S15P31E109-101 · 2026-10-20.

Mayu Otani, Yuta Nakashima, Esa Rahtu, Janne Heikkilä, *Rethinking the Evaluation of Video Summaries*, CVPR 2019. [원문](https://arxiv.org/pdf/1903.11328) · [공식 게재 페이지](https://openaccess.thecvf.com/content_CVPR_2019/html/Otani_Rethinking_the_Evaluation_of_Video_Summaries_CVPR_2019_paper.html).

확인 범위: 초록·공식 게재 페이지의 평가 문제와 대안 설명. PDF 본문 추가 추출이 실패하여 세부 실험표·전체 방법·부록을 검토했다고 주장하지 않는다. 코드 재현 없음.

원문은 요약 평가에서 선택·분할 절차가 점수에 큰 영향을 줄 수 있고, 무작위 요약도 강한 점수를 낼 수 있음을 분석한다. 프레임 중요도와 사람 중요도 간 순위 관계를 살피는 대안도 제안한다.

**우리 적용:** A가 높아진 원인을 신호 품질, 프레임 쌍 배치, 전체 커버리지로 나눠 비교한다. 균일 개별·균일 쌍·점수 순열 기준선, 동일 고유 이미지 수와 누적 전송량을 함께 기록한다. A와 실제 단계 내용의 관측 기회를 별도 측정한다.

**적용 한계:** 우리 라벨에는 사람의 연속적 중요도 점수가 없다. 논문의 순위 상관을 바로 계산하거나 경계 점수를 중요도 정답으로 바꿀 수 없다. 요약 벤치의 F1 문제를 모든 경계 F1이 무효라는 주장으로 확대하지 않는다.

판단: 평가 편향 감사 원칙은 적용, 새 중요도 지표를 바로 채택하지 않는다.

