# 보고서 공통 도구

보고서 그림과 Word·HTML 판을 팀이 같은 도구로 만들기 위한 폴더입니다. 원고는 Markdown으로 쓰고([보고서 양식](../../docs/templates/benchmark_report/README.md)), 그림은 `benchmark_style.py`로 그리고, Word·HTML은 `md_report`로 만듭니다. S15P31E109-131.

| 파일 | 하는 일 |
|---|---|
| `benchmark_style.py` | matplotlib 공통 스타일, 계열·사건 색, 공통 차트 함수 |
| `md_report/` | Markdown 원고 → Word(.docx)·HTML 변환기 |
| 그 밖의 `build_*.py`, `render_*.py` | 이전 보고서 전용 스크립트 (그대로 둠) |

## 그림: benchmark_style.py

```python
import sys; sys.path.insert(0, 'tools/reports')
import benchmark_style as bs
bs.apply()
fig, ax = bs.timeline(truth=[12, 40, 95], rows=[('Gemma · KTS', [11, 38, 60])], duration=170)
bs.save(fig, 'report/figures/fig1_timeline')   # PNG(Word용)와 SVG(HTML·저장소용)를 같이 저장
```

| 함수 | 쓰는 곳 |
|---|---|
| `bar_compare`, `line_trend`, `scatter_cost` | 기존 함수, 동작 변경 없음 |
| `rank_bars(labels, values, groups, top=N)` | 방법 순위. 계열 색, 행이 많으면 그림이 길어지고 `top`으로 상위 N개만 |
| `timeline(truth, rows, duration, tol)` | 경계 타임라인. 정답 검은 눈금, 매칭 후보 파란 실선, 비매칭 점선, 놓친 정답 주황 ✕. 행은 4개 이하 권장 |
| `heatmap(values, rows, cols)` | 방법 × 사건 같은 격자. 칸 글자 7.5pt, 빈 칸은 '–' |
| `stacked_share(labels, parts)` | 막대 하나를 비율로 나눈 누적 막대 |
| `fig_height(n_rows)` | 행 수에 맞춘 그림 크기 |
| `FAMILY_COLORS`, `EVENT_COLORS`, `label()` | S1 계열·조리 사건 고정 색과 한국어 이름. 같은 계열은 모든 보고서에서 같은 색 |

`save()`는 그림 안 글자가 7pt(`MIN_FONT_PT`)보다 작으면 경고합니다. 그림 안에는 제목을 넣지 않고 캡션에 씁니다.

## Word·HTML: md_report

```sh
cd tools/reports/md_report && npm install        # 처음 한 번
node tools/reports/md_report/build.js <원고.md>             # 같은 폴더에 .docx와 .html
node tools/reports/md_report/build.js <원고.md> --html      # HTML만
node tools/reports/md_report/build.js <원고.md> --out-dir 출력폴더 --header "머리말 문구"
node tools/reports/md_report/build.js <원고.md> --theme A          # 10-22 이전 A안 모양으로 다시 만들 때
```

- **읽는 Markdown:** `#`·`##`·`###` 제목, 문단, `-`·`1.` 목록(들여쓰기 2단계까지), 표(`---:`는 오른쪽 정렬), 이미지, 코드 블록, `**굵게**`, `` `코드` ``, `[링크](url)`, `---`. `<!-- -->` 주석은 출력에서 빠지므로 양식 안내를 지우지 않아도 됩니다.
- **머리 표:** 제목 바로 다음의 `항목 | 내용` 2열 표를 머리 표로 그리고, 그 아래에 목차를 넣습니다.
- **캡션:** `**그림 N.**`·`**표 N.**`으로 시작하는 문단. 그림 캡션은 그림과, 표 캡션은 표와 같은 쪽에 붙습니다.
- **디자인:** 팀 확정 **E안**이 기본입니다(2026-10-22). `--theme A`는 이전 A안 모양을 그대로 다시 만듭니다.
- **Word:** A4, 맑은 고딕, E안 색(진한 회색 제목, 회청색 표 머리, 파란 링크). 표 머리줄은 쪽마다 반복되고 행은 쪽 사이에서 잘리지 않습니다. 원고가 `.svg`를 가리키면 같은 이름의 `.png`를 넣습니다.
- **HTML:** 그림이 들어간 파일 하나. SVG는 그대로 넣어 확대해도 선명합니다. E안: 회색 책상 위 A4 종이, IBM Plex Sans KR(오프라인이면 맑은 고딕), 정답 성격 칸의 등급 배지, 절 제목 앞 표시 없음. 라이트·다크, 인쇄용 A4 스타일 포함.
- **확인:** `node tools/reports/md_report/test.js` (파서·검사기 테스트). 만든 Word는 Word에서 PDF로 내보내 쪽마다 확인합니다.

## 내용 검사: check.js

원고가 팀 내용 규칙을 지켰는지 검사합니다. 아무것도 고치지 않고 알려만 줍니다. `build.js`도 변환 전에 같은 검사를 돌려 결과를 출력합니다(변환은 막지 않음).

```sh
node tools/reports/md_report/check.js <원고.md>                 # 공통 규칙 v2.1 (기본, 2026-10-22 채택)
node tools/reports/md_report/check.js <원고.md> --rules v2      # 이전 규칙 v2로 쓴 문서
node tools/reports/md_report/check.js <원고.md> --strict        # 오류가 있으면 실패 코드 1
node tools/reports/md_report/build.js <원고.md> --rules none    # 변환 때 검사 끄기
```

| 검사 | 수준 |
|---|---|
| 제목 아래 머리 표, 필수 칸(v2.1 12칸 / v2 13칸), 빈 칸 | 오류 |
| 필수 절 11개(요약 ~ 정정 이력), 요약 첫 문단 "쉽게 말하면:" | 오류 |
| 남은 양식 자리표시자 `[이름]` 등 (링크·체크박스 제외) | 경고 |
| "무엇을 놓쳤나" 원인 분류가 고정 단어 7개 중 하나인지 / 결과 표 "반복 수 · 범위" 열 (v2.1) | 오류 / 경고 |
| 양식에 없는 머리 표 칸 | 참고 |

규칙 목록은 `md_report/rules.json` 한 곳에 있습니다. 양식이 바뀌면 이 파일만 고칩니다(v2.1 = 채택된 공통 규칙, [양식 README](../../docs/templates/benchmark_report/README.md); v2 = 이전 규칙 S15P31E109-125).

표 너비 계산, 행 분리 방지, 한글·영문 사이 자동 간격 끄기는 고지혁의 S1 보고서 변환기(`experiments/boundary_detection/20261020_s1bench_unified/tools/docx_build`)를 일반화했습니다. 그 보고서는 기존 빌더를 그대로 써도 됩니다.
