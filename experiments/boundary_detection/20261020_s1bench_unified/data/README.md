# 정리된 벤치마크 데이터 (`data/`)

s1bench 벤치마크 결과를 표 하나에 한 종류씩 정리한 CSV다. 모든 파일은 UTF-8(BOM) CSV이며 시간 단위는 초다. 방법 이름과 계열은 [methods.csv](methods.csv)(= `report/method_catalog.csv`)를 따른다. 표는 `tools/export_clean_data.py`와 `tools/export_figure_csv.py`로 저장된 후보·점수 파일에서 만들었고, 검출기를 다시 실행하지 않았다.

## 공통 열

| 열 | 뜻 |
|---|---|
| `method_id` / `method` | 기존 방법 ID / 읽기 쉬운 이름 |
| `features` / `segmenter` | 특징 계열 / 후보 선택 방식 |
| `budget_per_min` | 분당 후보 수 2·4·8. `preset`은 고정 설정, `raw`는 FlowGEBD 전체 후보, `dense`는 모든 초 |
| `tolerance_s` | 매칭 허용 오차(초). 후보와 정답이 이 안에 있으면 일대일로 짝지을 수 있다 |
| `answers` / `candidates` / `found` | 정답 경계 수 / 후보 수 / 짝지어진 수 |
| `precision` / `recall` / `f1` | found / candidates, found / answers, 2·found / (answers + candidates) |

## 표

| 파일 | 한 줄의 단위 | 내용 |
|---|---|---|
| `methods.csv` | 방법 | 59개 방법의 이름, 계열, 입력, 예산, 출처(영어·한국어) |
| `videos.csv` | 영상 | 32편의 요리, 검수자, 길이, 해상도·방향, 경계 수, 분당 경계 수, 라벨 밀도 묶음, 대응 스프레드시트 시트 |
| `benchmark_summary.csv` | 방법 × 예산 × 허용 오차 | 32편 합산 P/R/F1, macro F1(영상별 평균), 짝의 평균 오차. 허용 오차 0.5·1·3·5초 |
| `benchmark_per_video.csv` | 영상 × 방법 × 예산 × 허용 오차 | 영상별 점수와 짝의 평균 오차 |
| `candidates.csv` | 후보 하나 | 영상 × 방법 × 예산의 후보 시각 전체 |
| `ranking.csv` | 예산 × 방법 | 분당 2·4·8개에서 ±3·±5초 순위, P/R/F1, 같은 예산 균일 간격 대비 F1 차이 |
| `density_groups.csv` | 밀도 묶음 × 방법 × 예산 × 허용 오차 | 라벨 밀도 묶음별 합산 점수(±3·±5초) |
| `gemma_input_ablation.csv` | 방법 × 예산 × 허용 오차 | Gemma 방법의 입력 비교: 원본 해상도 전체 프레임 FP32 vs 조리 영역 crop bf16 |
| `spreadsheet_summary.csv` | 영상 묶음 × 방법 × 예산 × 정답 세트 × 허용 오차 | 같은 후보를 스프레드시트 정답과 Dataset 정답에 각각 매칭한 합산 점수. 13편 전체와 필라프3를 뺀 12편 |
| `spreadsheet_per_video.csv` | 영상 × 방법 × 예산 × 정답 세트 × 허용 오차 | 위의 영상별 점수 |
| `spreadsheet_label_agreement.csv` | 영상 × 허용 오차 | 두 정답 세트의 일치. Dataset 경계 중 스프레드시트에 있는 비율, 그 반대 비율, 일치 F1 |
| `runpy_candidate_scores.csv` | 영상 × run.py 방법 × 허용 오차 | 장효준 `run.py` 자체 지표: 분당 3개 후보, ±1·2·5초 |
| `runpy_observation_scores.csv` | 분할 × run.py 방법 × 프레임 예산 | 장효준 `run.py` 자체 지표: 프레임 예산(0.25·0.5·1 fps)별 경계 관측률 |
| `figures/<그림>.points.csv` | 표시 요소 하나 | 그림 7개의 정답, 후보(짝 있음/없음), 놓친 정답, 짝의 시각과 오차, 정답 라벨(읽기용). ±3·±5초 |
| `figures/<그림>.summary.csv` | 그림 × 영상 × 방법 × 정답 세트 × 허용 오차 | 그림별 P/R/F1. 토마토 파스타3 그림은 강조 구간(174–341초)의 후보 수도 담는다 |

## 정의와 주의

- **정답:** Dataset 각 영상의 첫 구간을 뺀 모든 구간 시작 시각(32편, 419개). 라벨 문구는 점수에 쓰지 않는다. 32편 모두 같은 정답으로 취급한다.
- **스프레드시트 정답:** `references/spreadsheet/labels/`의 각 행 시작 시각(첫 행 제외). 리조또3의 `1분17초~1분10초`는 1분1초 오기로 보고 61초로 보정했다. 그래서 일치 수가 엑셀을 직접 읽은 `runs/20261019_xlsx_compare`보다 ±5초에서 1개 많다(225 → 226).
- **라벨 밀도 묶음:** 분당 경계 수로 나눈 영상 묶음이다. coarse 15편(1.05–2.32개/분), medium 10편(2.60–3.57개/분), fine 7편(4.10–10.65개/분).
- **run.py 지표:** 장효준 `run.py`의 자체 평가 방식이며 s1bench 평가와 정답 규칙(같은 라벨 연속 구간 제외)과 예산이 다르다. 두 평가 방식의 점수를 직접 비교하지 않는다.
- 같은 데이터로 고르고 평가했으며 별도 평가 분할은 없다.
