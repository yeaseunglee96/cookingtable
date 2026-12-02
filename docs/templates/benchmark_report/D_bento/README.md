# 벤치마크·방법론 보고서 양식 D안 · 벤토 카드형

Jira: S15P31E109-51 · 다른 안과 같은 섹션 순서와 평가 지표 정의를 쓰고, 디자인만 다릅니다. 전체 안 목록은 상위 [README](../README.md)를, 기본 안은 [A_default](../A_default/README.md)를 봅니다.

연한 회색 바탕 위에 흰 카드를 배치합니다. 고정폭 영문 대문자 라벨, 큰 고정폭 숫자, 추세선, 77개 조건 점 매트릭스, 흑백 단계 타임라인을 씁니다. 녹색(#1F9D55)은 "기준보다 좋음"과 참조 경계에만 씁니다. HTML은 크롬 그라데이션 재현 정보 배너와 경로 복사 버튼이 있습니다.

| 파일 | 용도 |
|---|---|
| 벤치마크_방법론_보고서_양식_D_벤토.docx | Word 양식. 복사해서 채웁니다. 마지막의 작성 규칙은 제출 전에 삭제합니다. |
| benchmark-report-bento.html | 브라우저에서 바로 여는 HTML 양식. 77조건 실험 값으로 채운 작성 예시입니다. |
| make_figures.py | 이 안의 색으로 그림을 다시 만듭니다: fig_spark.png(1~30위 점수 추세선), fig_matrix.png(77개 조건 점 매트릭스, 0.90 이상 진하게), fig_timeline.png(흑백 단계 타임라인) |
| build_template_d.js | Word 양식을 다시 만듭니다. 규칙이나 디자인을 바꿀 때만 씁니다. |

## 쓰는 순서

1. Word 양식을 실험 폴더의 `report/YYYYMMDD_JIRA키_제목.docx`로 복사합니다.
2. 점선 밑줄이나 `[대괄호]`로 표시된 채울 자리를 실제 값으로 바꿉니다. 참조 라벨이 사람 정답인지 반드시 씁니다.
3. 그림은 `make_figures.py`를 본떠 자기 실험 결과로 그린 뒤 Word에 넣습니다.
4. 기록이 없는 값은 0이 아니라 "미기록"으로 씁니다.

## 글꼴과 색

본문 맑은 고딕 10pt(HTML은 Pretendard), 라벨과 숫자는 Consolas(HTML은 IBM Plex Mono). 큰 숫자 32pt.

## 다시 만들기

```sh
pip install matplotlib
python docs/templates/benchmark_report/D_bento/make_figures.py
cd docs/templates/benchmark_report/D_bento && npm install --no-save docx@9.5.1 && node build_template_d.js
```

그림 데이터는 `experiments/boundary_detection/all_methods_20261013/`의 `ranking.csv`, `reference.json`, `results/*/result.json`에서 읽습니다. 참조 경계는 Codex 시각 검토 결과이며 사람 정답이 아닙니다.
