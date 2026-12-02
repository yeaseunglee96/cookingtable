# 벤치마크·방법론 보고서 양식 B2안 · 모노톤 가독성 개선

Jira: S15P31E109-49 · 다른 안과 같은 섹션 순서와 평가 지표 정의를 쓰고, 디자인만 다릅니다. 전체 안 목록은 상위 [README](../README.md)를, 기본 안은 [A_default](../A_default/README.md)를 봅니다.

B안의 구조를 유지하고 읽기 쉽게 고친 안입니다. 섹션명을 한글로 크게(영문은 그 위에 작게) 쓰고, 본문을 키우고 회색을 진하게 했습니다. 요약에 핵심 숫자 3개 줄을 두고 게이지와 표를 키웠습니다.

| 파일 | 용도 |
|---|---|
| 벤치마크_방법론_보고서_양식_B2_모노톤_가독성.docx | Word 양식. 복사해서 채웁니다. 마지막의 작성 규칙은 제출 전에 삭제합니다. |
| benchmark-report-mono-b2.html | 브라우저에서 바로 여는 HTML 양식. 77조건 실험 값으로 채운 작성 예시입니다. |
| make_figures.py | 이 안의 색으로 그림을 다시 만듭니다: fig_bar.png(방법별 종합 점수 가로 막대), fig_scatter.png(입력 토큰 대비 종합 점수) |
| build_template_mono_b2.js | Word 양식을 다시 만듭니다. 규칙이나 디자인을 바꿀 때만 씁니다. |

## 쓰는 순서

1. Word 양식을 실험 폴더의 `report/YYYYMMDD_JIRA키_제목.docx`로 복사합니다.
2. 점선 밑줄이나 `[대괄호]`로 표시된 채울 자리를 실제 값으로 바꿉니다. 참조 라벨이 사람 정답인지 반드시 씁니다.
3. 그림은 `make_figures.py`를 본떠 자기 실험 결과로 그린 뒤 Word에 넣습니다.
4. 기록이 없는 값은 0이 아니라 "미기록"으로 씁니다.

## 글꼴과 색

본문 맑은 고딕 10.5pt, 섹션명 한글 12.5pt 굵게 + 영문 7.5pt, 제목 26pt. 숫자·경로는 Consolas.

## 다시 만들기

```sh
pip install matplotlib
python docs/templates/benchmark_report/B2_mono_readable/make_figures.py
cd docs/templates/benchmark_report/B2_mono_readable && npm install --no-save docx@9.5.1 && node build_template_mono_b2.js
```

그림 데이터는 `experiments/boundary_detection/all_methods_20261013/`의 `ranking.csv`, `reference.json`, `results/*/result.json`에서 읽습니다. 참조 경계는 Codex 시각 검토 결과이며 사람 정답이 아닙니다.
