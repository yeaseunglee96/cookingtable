# 벤치마크·방법론 보고서 양식 A안 · 기본

Jira: S15P31E109-47 · 첫 초안입니다. 진녹색 강조, 표지·작성 규칙·목차·1~8장 고정 구조의 보고서형입니다. 전체 안 목록은 상위 [README](../README.md)를 봅니다.

| 파일 | 용도 |
|---|---|
| 벤치마크_방법론_보고서_양식.docx | Word 양식. 복사해서 채웁니다. 2쪽의 작성 규칙은 제출 전에 삭제합니다. |
| ../../../../tools/reports/benchmark_style.py | 그래프 공통 스타일(맑은 고딕, 진녹색 강조 + 회색 기준, 축/격자 규칙) |
| make_example_figures.py | 양식에 들어간 예시 그림을 다시 만듭니다. |
| build_template.js | 양식 .docx를 다시 만듭니다. 규칙을 바꿀 때만 사용합니다. |
| figures/ | 양식에 들어간 예시 그림 (막대·산점도·선) |

## 쓰는 순서

1. 양식을 실험 폴더의 `report/YYYYMMDD_JIRA키_제목.docx`로 복사합니다.
2. 회색 기울임 `[대괄호]` 문구를 실제 내용으로 바꿉니다. 표지의 참조 라벨 성격은 반드시 채웁니다.
3. 그래프는 아래처럼 공통 스타일로 그리고, PNG를 Word에 넣은 뒤 캡션(그림 N.)을 붙입니다.
4. Word에서 목차를 마우스 오른쪽 → 필드 업데이트합니다.

```python
import sys; sys.path.insert(0, 'tools/reports')
from benchmark_style import apply, bar_compare, save
apply()
fig, ax = bar_compare(['방법 A', '균등 추출'], [0.94, 0.93], highlight={'방법 A'}, xlabel='종합 점수 (0–1, 높을수록 좋음)')
save(fig, 'experiments/<주제>/<실험>/report/fig_score')  # .png(Word) + .svg(HTML)
```

| 보여줄 것 | 그래프 | 함수 |
|---|---|---|
| 방법 간 점수 비교 | 가로 막대 | `bar_compare` |
| 설정 변화(FPS, 해상도, 장수)에 따른 변화 | 선 그래프 | `line_trend` |
| 비용 대비 정확도 | 산점도 | `scatter_cost` |

## 다시 만들기

```sh
pip install matplotlib
python docs/templates/benchmark_report/A_default/make_example_figures.py
cd docs/templates/benchmark_report/A_default && npm install --no-save docx@9.5.1 && node build_template.js
```

`fig_line`은 그래프 모양을 보여주기 위한 가상 값입니다. 막대와 산점도는 `all_methods_20261013/ranking.csv`의 실제 값입니다.
