# 벤치마크·방법론 보고서 양식 C안 · 조리 단계 타임라인 연구 노트형

Jira: S15P31E109-50 · 다른 안과 같은 섹션 순서와 평가 지표 정의를 쓰고, 디자인만 다릅니다. 전체 안 목록은 상위 [README](../README.md)를, 기본 안은 [A_default](../A_default/README.md)를 봅니다.

01~08 번호 섹션, 주황 강조색(#D2561C), 머리말 아래 참조 라벨 안내 상자, 핵심 숫자 4칸, 정의 표로 구성합니다. 중심 그림은 참조 경계와 방법별 조리 단계 구간을 한 축에 나란히 놓은 타임라인입니다. HTML은 왼쪽 목차가 고정되고 라이트/다크 테마를 지원합니다.

| 파일 | 용도 |
|---|---|
| 벤치마크_방법론_보고서_양식_C_연구노트.docx | Word 양식. 복사해서 채웁니다. 마지막의 작성 규칙은 제출 전에 삭제합니다. |
| benchmark-report-c.html | 브라우저에서 바로 여는 HTML 양식. 77조건 실험 값으로 채운 작성 예시입니다. |
| make_figures.py | 이 안의 색으로 그림을 다시 만듭니다: fig_timeline.png(참조·1위·기준 방법의 단계 타임라인), fig_dotplot.png(상위 10개 종합 점수 점 그래프) |
| build_template_c.js | Word 양식을 다시 만듭니다. 규칙이나 디자인을 바꿀 때만 씁니다. |

## 쓰는 순서

1. Word 양식을 실험 폴더의 `report/YYYYMMDD_JIRA키_제목.docx`로 복사합니다.
2. 점선 밑줄이나 `[대괄호]`로 표시된 채울 자리를 실제 값으로 바꿉니다. 참조 라벨이 사람 정답인지 반드시 씁니다.
3. 그림은 `make_figures.py`를 본떠 자기 실험 결과로 그린 뒤 Word에 넣습니다.
4. 기록이 없는 값은 0이 아니라 "미기록"으로 씁니다.

## 글꼴과 색

본문 맑은 고딕 10.5pt(HTML은 IBM Plex Sans KR 15px), 섹션 제목 16pt 굵게, 번호·숫자·경로는 Consolas(HTML은 IBM Plex Mono). 단계 색은 make_figures.py의 STAGES로 고정합니다.

## 다시 만들기

```sh
pip install matplotlib
python docs/templates/benchmark_report/C_research_sheet/make_figures.py
cd docs/templates/benchmark_report/C_research_sheet && npm install --no-save docx@9.5.1 && node build_template_c.js
```

그림 데이터는 `experiments/boundary_detection/all_methods_20261013/`의 `ranking.csv`, `reference.json`, `results/*/result.json`에서 읽습니다. 참조 경계는 Codex 시각 검토 결과이며 사람 정답이 아닙니다.
