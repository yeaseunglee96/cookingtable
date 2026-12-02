# 벤치마크·방법론 보고서 양식 E안 · 라이브러리 + A4 보고서

Jira: S15P31E109-88 · 작성: 진미리 · 팀 양식 선택 전 시안입니다. 전체 안 목록은 상위 [README](../README.md)를 봅니다.

문서 양식과 그 문서를 모아 보는 페이지를 같은 톤으로 맞춘 안입니다. 실험 기록 전체를 보는 라이브러리 페이지와, 기록 하나를 A4로 읽는 보고서·방법론 카드가 같은 글꼴, 색, 정답 등급 배지, 머리줄을 씁니다. 두 파일은 서로 링크로 이어집니다.

| 파일 | 용도 |
|---|---|
| library.html | 문서정리 페이지. `experiments/index.csv`의 기록 전체(2026-10-22 갱신 때 51개)를 S1–S4 단계, 정답 등급, 실험·지원으로 거르고, 펼치면 보고서 1쪽 머리와 같은 메타 칸이 나옵니다. |
| report.html | A4 견본. 실험 보고서 3쪽(요약 · S1 근거 · S2·비용·한계·재현)과 방법론 카드 1쪽. S15P31E109-31 기존 결과로 채웠고, 양식 설명 표식(A–O)과 README 빈 양식이 함께 있습니다. |
| library_template.html | library.html의 원본 틀. 디자인을 바꿀 때 이 파일을 고칩니다. |
| build_library.js | `experiments/index.csv`가 바뀌면 library.html을 다시 만듭니다. |

```sh
node docs/templates/benchmark_report/E_library_report/build_library.js
```

## 다른 안과 다른 점

- 숫자마다 정답 등급을 붙입니다. A 사람 합의 · B 사람 개인 · C 사람 검수 AI · D 기계·AI 참조 · – 비교 없음. 라이브러리 첫 화면에 사람 합의 정답(A)이 0개라는 사실도 그대로 보입니다.
- 1쪽 제목은 질문, 바로 밑에 한 문장 답. 결론과 반대되는 결과(-31의 S2 mIoU)는 따로 소제목을 두고 굵은 한 줄로 먼저 씁니다.
- 색은 데이터에만 씁니다. 방법 색은 특징 기준으로 고정합니다: 회색 기준선, 주황 색 특징(Lab·HSV), 파랑 임베딩(CLIP·DINOv2), 초록 다중 특징(PMSC). 막대는 0에서 시작합니다.
- 비용 칸이 필수입니다. 모델 요청 수와 토큰은 기록된 값만 쓰고, 기록이 없으면 "미기록"으로 씁니다.

## 글꼴

IBM Plex Sans KR(본문·제목)과 IBM Plex Mono(숫자·라벨)를 Google Fonts에서 불러옵니다. 오프라인이면 맑은 고딕과 Consolas로 대체됩니다.

## 근거와 한계

- 보고서 수치는 `experiments/boundary_detection/20261016_S15P31E109-31_weekend/runs/20261016_initial/`의 `all_conditions.csv`, `aggregate_scores.csv`, `s2_comparison_summary.json`에서 다시 집계했고, 원본과 불일치 0건을 확인했습니다. 새 실행이나 모델 호출은 없습니다.
- -31의 작성자는 README에 이름이 없어 Git 작성자(janghyojoon)로 적었습니다.
- 라이브러리의 실행일은 폴더 이름에 있는 날짜만 씁니다. 정답 등급은 `index.csv`의 `reference_status`를 위 다섯 등급으로 옮긴 것이며, 매핑은 `build_library.js` 맨 위에 있습니다.
- Robotable 로고는 넣지 않았습니다. 팀이 정하면 추가합니다.
