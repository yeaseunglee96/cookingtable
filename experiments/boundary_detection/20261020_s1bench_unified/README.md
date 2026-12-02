# S1 전이 후보 통합 벤치마크 (s1bench)

Jira: 미지정 · 기준 데이터: Dataset 커밋 `935cf2c5` · 참조 정답: 개인 사람 검수본 32편 · 모델 API 호출: 없음

라벨을 보지 않는 S1 전이 후보 검출 방법 59개를 Dataset 32편에서 비교한다. 검수 구간은 451개, 경계 시각은 419개다. 모든 방법은 같은 영상, 같은 정답, 같은 후보 예산, 같은 매칭 규칙으로 평가한다. 방법 이름은 [방법 이름 사전](report/METHOD_NAMES.md)을 따른다.

**방법별 특성 보고서 (초안, 팀 결정 전):** [S1 전이 후보 검출: 방법별로 무엇을 잡고 무엇을 놓치는가](report/S1_후보검출_방법별_특성_보고서.md). 공유용 HTML·Word본은 [docs/reports/s1_method_style_20261020/](../../../docs/reports/s1_method_style_20261020/README.txt)에 있다 ([HTML](../../../docs/reports/s1_method_style_20261020/index.html) · [Word](../../../docs/reports/s1_method_style_20261020/S1_후보검출_방법별_특성_보고서.docx)). 라벨 밀도가 영상마다 달라 순위만으로는 방법을 고르기 어렵다. 그래서 계열(Gemma·CLIP 임베딩, 색·질감 통계, 픽셀 움직임)별로 어떤 조리 사건을 잡고 놓치는지를 정리해 S2 설계의 기준으로 삼는다. 49개 방법의 순위표도 포함한다.

## 정답과 평가

- **정답:** 각 영상 라벨 CSV에서 첫 구간을 뺀 모든 구간의 시작 시각이다. 라벨 문구는 쓰지 않는다. 32편 모두 개인 사람 검수본이며 출처와 관계없이 같은 정답으로 취급한다. 팀 합의본은 아니다.
- **후보 예산:** 분당 2·4·8개이며 k = round(분당 개수 × 영상 길이(초) / 60)다. 고정 설정 방법은 `preset`, FlowGEBD 전체 후보는 `raw`, 모든 초는 `dense`로 기록한다.
- **매칭:** 일대일 매칭이다. 매칭 수를 최대로 하고, 그다음 오차 합을 최소로 한다. 허용 오차는 ±0.5·1·3·5초다. P/R/F1은 영상을 합산한 값이고 `macro_f1`은 영상별 F1의 평균이다.
- **라벨 비공개 원칙:** 예측 단계는 라벨을 열지 않고 `candidates/<video_id>.json`을 고정한다. 라벨은 평가 단계에서만 읽는다.
- **별도 정답:** 로보터블 제공 정답 스프레드시트를 [references/spreadsheet/](references/spreadsheet/NOTES.md)에 CSV로 옮겼다. Dataset과 분리해 두었으며 시트 13개가 Dataset 영상에 대응한다.

## 주요 결과 (32편, 분당 4개, ±5초)

| 방법 | 기존 ID | P | R | F1 |
|---|---|---|---|---|
| Gemma · KTS | `egemma_kts_1fps` | 0.493 | 0.697 | **0.578** |
| Gemma · split tree (RBF) | `ptt_rbf_tree` | 0.493 | 0.697 | **0.578** |
| Gemma · PELT (L2) | `ptt_l2_pelt_budget` | 0.493 | 0.690 | 0.575 |
| Gemma · PELT (RBF) | `ptt_rbf_pelt_budget` | 0.493 | 0.687 | 0.574 |
| Gemma · split tree (L2) | `ptt_l2_tree` | 0.485 | 0.685 | 0.568 |
| Gemma · window change | `egemma_window_change_1fps` | 0.471 | 0.666 | 0.552 |
| Gemma · local similarity | `egemma_local_similarity_1fps` | 0.470 | 0.663 | 0.550 |
| CLIP · PELT (RBF) | `clip_rbf_pelt_budget` | 0.451 | 0.630 | 0.525 |
| CLIP · KTS | `clip_kts_1fps` | 0.446 | 0.630 | 0.522 |
| Lab colour · 5 s window change (장효준 run.py 최고) | `e109_lab_tw5` | 0.439 | 0.621 | 0.514 |
| Frame diff · 4 fps | `frame_difference_4fps` | 0.424 | 0.599 | 0.496 |
| Uniform spacing | `uniform` | 0.346 | 0.489 | 0.406 |

전체 방법·예산·허용 오차는 [summary_starts.csv](runs/20261019_unified/summary_starts.csv)에 있다.

- 같은 32편에서 방법을 고르고 평가했으며 별도 평가 분할이 없다. 0.01 안팎의 차이는 같은 수준으로 본다.
- F1은 분당 예산과 영상별 라벨 밀도의 관계에 크게 좌우된다. 레시피 단계 라벨(분당 1~2개)은 정밀도를, 1~2초 간격으로 붙은 "투입 → 조리" 경계는 재현율을 제한한다.
- 스프레드시트 정답은 같은 영상에서 경계가 약 1.7배 많고 Dataset 경계의 93%를 포함한다. 여기서 Gemma · KTS의 F1은 0.682지만 균일 간격도 비슷하게 오른다. 방법 비교는 같은 예산에서 균일 간격과의 차이로 한다.

## 폴더

| 경로 | 내용 |
|---|---|
| `runs/20261019_unified/` | 주 결과. `candidates/`, `metrics_starts.json`, `summary_starts.csv`, `tol5_table_starts.md`, 라벨 밀도별 묶음(`style_*`), 타임라인 그림(`figures/`, svg·json; CSV는 `data/figures/`), 실행 로그(`logs/`) |
| `data/` | 정리된 CSV 표: 방법 이름·계열, ±3·±5초 점수, 후보 전체, 순위, 라벨 밀도 묶음, Gemma 입력 비교, 스프레드시트 비교, run.py 자체 지표, 그림 데이터. [data/README.md](data/README.md) 참조 |
| `runs/20261019_e109_run_all32/` | 장효준 `run.py`를 수정 없이 32편에 실행한 원본 출력(protocol, 점수, 순위, 선택 프레임, 2fps 특징·신호 npz는 Git LFS) |
| `runs/*/features/` | Gemma·CLIP 특징 캐시(npz, Git LFS) |
| `runs/20261019_ablation_egemma_roi_bf16/` | 같은 벤치마크를 이전 Gemma 입력(조리 영역 crop, bf16)으로 계산한 비교 결과 |
| `runs/20261019_xlsx_compare/` | 스프레드시트 정답 대비 점수. 엑셀 원본을 직접 읽은 버전이며 리조또3 오기(77초 → 61초) 보정 전이다 |
| `report/` | 방법 이름 사전과 `method_catalog.csv`. 방법별 특성 보고서: 원고 `body.md`, 부록을 붙인 조립본 `.md`, 그림(`figures/`, png·svg), 표 원자료(`data/`). HTML·Word본은 `docs/reports/s1_method_style_20261020/`에 둔다 |
| `runs/20261020_style/` | 보고서의 사건 유형 분석 결과. 경계별 사건 분류(`event_inventory.csv`), 사건 유형별 포착률(`catch_by_event.csv`), 정답과 떨어진 후보(`far_candidates.csv`), 두 방법 조합(`complementarity.csv`), 히트맵·타임라인 자료(json) |
| `references/spreadsheet/` | 스프레드시트 정답 CSV, 원본 셀 텍스트, 원본 xlsx, 변환 기록 |
| `s1bench/`, `tools/`, `tests/` | 벤치마크 코드, 감사·가져오기·표 도구, 단위 테스트 |
| `docs/`, `archive/` | S1 아카이브 방법 안내와 원본 코드 64개(바이트 동일 보존) |
| `README_en.md` | 작업 폴더(`Robotable/s1_methods`) 기준의 상세 영어 안내. 경로는 `results/` 기준이며 여기서는 `runs/`에 대응한다 |

## 재현

코드는 `Robotable/s1_methods`에서 작성하고 실행했다. 이 폴더는 2026-10-20 11:40 시점의 사본이며, 방법별 특성 보고서(`report/`의 보고서 파일·`figures/`·`data/`)와 그 도구, `runs/20261020_style/`은 같은 날 12:50에 추가로 옮겼다.

- **평가와 표:** 저장된 후보로 다시 만들 수 있다. 저장소 루트의 Dataset을 자동으로 찾는다.

  ```sh
  python run.py evaluate --out runs/20261019_unified --tolerances 0.5,1,3,5
  python tools/report_table.py runs/20261019_unified/summary_starts.csv --tol 5
  python -m unittest discover -s tests -v
  ```

- **특징 계산:** Gemma·키트·VideoTree 방법은 같은 Robotable 체크아웃의 `robotable_videotree`와 `portable-transition-tests`를 불러온다. `s1bench/paths.py`가 상위 폴더를 Robotable로 보기 때문에 이 폴더만으로는 해당 방법의 후보를 다시 계산할 수 없다. 특징 캐시는 `runs/20261019_unified/features/`(Gemma 전체 프레임 FP32, CLIP)와 `runs/20261019_ablation_egemma_roi_bf16/features/`(Gemma crop bf16)에 Git LFS로 저장했다. 같은 파일을 `cache/`에 두면 다시 계산하지 않는다.
- **`e109_*` 후보:** 장효준 주말 `run.py`를 수정 없이 32편에 실행한 순위를 s1bench 예산으로 가져왔다. 그 실행 결과는 `runs/20261019_e109_run_all32/`에 있다.
- **방법별 특성 보고서:** `report/body.md`를 고친 뒤 아래 순서로 다시 만든다. 분석·그림 도구는 작업 폴더 경로를 기준으로 하므로 이 폴더에서는 `results/unified` → `runs/20261019_unified`, `results/style` → `runs/20261020_style`, `results/ablation_egemma_roi_bf16` → `runs/20261019_ablation_egemma_roi_bf16`에 대응한다. 그림은 저장소의 `tools/reports/benchmark_style.py` 양식을 쓴다. Word 변환에는 Node.js와 `docx`·`jszip` 패키지가 필요하다.

  ```sh
  python tools/style_analysis.py        # 사건 유형 분석 (results/style)
  python tools/report_stats.py          # 표 원자료 (report/data)
  python tools/make_report_figures.py   # 그림 (report/figures)
  python tools/assemble_report.py       # body.md + 부록 → 조립본 .md
  python tools/build_report_html.py     # 그림을 넣은 단일 HTML
  cd tools/docx_build && npm install && node build_report_docx.js   # A4 Word
  ```

  HTML·Word는 `report/`에 만들어진다. 공유본을 갱신하려면 HTML을 `docs/reports/s1_method_style_20261020/index.html`로, Word를 같은 폴더로 옮긴다.

- **환경:** `computer_vision` conda 환경(픽셀 방법·평가), `Robotable/.venv-gpu`(EmbeddingGemma·CLIP, transformers 5), `Robotable/.venv-e109run`(run.py·스프레드시트).
- **비용:** 외부 모델 API 호출은 없다. EmbeddingGemma-2와 CLIP 특징은 로컬 GPU로 계산했다. 실행 시간은 `logs/`에 있으며 체계적으로 측정하지는 않았다.

## 한계

- 별도 평가 분할 없이 같은 데이터로 고르고 평가했다.
- 1fps 샘플링이라 1초보다 짧은 전환의 위치 정밀도가 낮다.
- 정답은 개인 사람 검수본이다. 라벨 밀도가 영상마다 분당 1~10개로 달라 고정 예산 점수가 흔들린다.
- 조리 영역 ROI는 가로 영상 기준으로 정했지만 세로 영상에도 같은 비율로 적용했다.
- `experiments/index.csv` 등록은 다른 작업자의 경로 선점 때문에 후속 커밋으로 미룬다.
