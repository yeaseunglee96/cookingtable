# S2·S3 동시 실험 (S1 구간 묶음 판독)

설계 문서: [S1 구간에서 고른 프레임만 묶어 판독해도 팀 라벨링 방식만큼 경계와 라벨을 맞힐 수 있는가](../../../research/decisions/20261023_S2_프레임선별_실험설계.md) (S15P31E109-197 개정판). 역할, 영상 분배, 파일 규격, 계산 규칙은 설계 문서 부록 A가 원본이다. 이 README는 실행 방법과 현재 상태만 적는다. 폴더 이름은 1차 설계(S15P31E109-180) 때 정한 것을 그대로 쓴다.

## 상태

**결과(2026-10-27, 16편):** `m2_n8_b0`(S1 후보 ±2초 + 8초 안전망)이 토큰 0.53배로 경계 F1 ±5초 0.709를 냈다(대조군 0.674, 상한 `full_s1batch` 0.712). 대조군 대비 ΔF1 +0.036 (95% −0.004 ~ +0.077)이라 "대조군과 대등하거나 그 이상"으로 읽는다. 판정 기준이 팀 확인 전이라 채택이 아닌 제안이다. 최종 보고서: [report/body.md](report/body.md) ([HTML](report/body.html), S15P31E109-212).

| 항목 | 상태 |
|---|---|
| 공통 코드 (`config.yaml`, `inputs/`, `common.py`, `select_frames.py`, `evaluate.py`, `verbs.yaml`) | 작성 완료 (박재현, S15P31E109-202). 동사 사전 고정(2026-10-26) |
| 판독기·프롬프트 (`read.py`, `prompts/`) | 진미리 (S15P31E109-185) |
| 예시 선별 파일 (`fixtures/selections/`) | `dccab305e722` 6개 조건. `select_frames.py` 결과와 같음 |
| 1편 검증 | 완료. `20261027_pilot`(묶음 모드 한 장씩)과 `20261027_pilot_v2`(두 장 시트, 대조군은 pilot 기록 복사). 판독 진미리, 채점 박재현. 채점 결과 `runs/20261027_pilot*/metrics/` |
| 16편 본 실행 (`20261027_v1`) | 완료. 박재현 8편(S15P31E109-204, 메모 [notes_박재현.md](runs/20261027_v1/notes_박재현.md)) + 진미리 8편(S15P31E109-185, 메모 [notes_진미리.md](runs/20261027_v1/notes_진미리.md)). 7개 조건, 토큰 합 16,452,171(실패 시도 포함). 합산 `runs/20261027_v1/metrics/summary.csv` |
| 최종 보고서 (`report/`) | 완료 (S15P31E109-212). 원고 `body.md`, HTML `body.html`, 표 `tables.md`, 그림 `figures/`. 그림·표는 `report/make_report_assets.py`로 다시 만든다 |
| 같은 폴더를 쓴 후속 실행 | `runs/20261027_s2prop/` = S15P31E109-239(이예승, `m1_n16_b0` 실제 판독), `runs/20261028_s2_282/` = S15P31E109-282(이예승, `m1_n8_b0` 실제 판독). 보고서는 각 실험 폴더에 있다 |
| 판독기 개발 기록 | `runs/pilot_20261023/`, `runs/20261024_v1/`, `runs/20261026_reader_smoke/` (진미리, S15P31E109-185 프롬프트·판독기 시험) |
| 1차 설계 시험 실행 | `runs/20261023_smoke/` ([실행 기록](runs/20261023_smoke/notes_박재현.md)). `replay.py`와 `common.combos()`는 이 기록 재현용이다 |

## 실행

저장소 루트에서 실행한다. Python 3.12, `pip install -r experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net/requirements.txt`. 채점의 라벨 유사도는 처음 실행할 때 임베딩 모델을 내려받는다(CPU로 충분).

```sh
E=experiments/frame_sampling/20261023_S15P31E109-180_s2_margin_safety_net
python $E/select_frames.py --run 20261027_v1 --cond all --runner <이름>          # 선별 파일 (모델 호출 없음)
python $E/read.py ...                                                           # 판독 (진미리 read.py 안내 참고)
python $E/evaluate.py per-video --run 20261027_v1 --runner <이름>                # 경계·영상별 지표
python $E/evaluate.py summary --run 20261027_v1                                  # 16편 합산·짝지은 신뢰구간 (박재현)
python $E/evaluate.py verify --videos dccab305e722                               # A7 검증 1·2 (오라클·자기 일치·예시 파일)
```

`--reader oracle`을 주면 판독 기록 대신 정답 라벨로 판독한 것처럼 계산한다. 코드 검증용이며 결과 보고에 쓰지 않는다.

## 설계 문서와 다른 점

- 선별기 파일 이름은 설계 문서의 `select.py` 대신 `select_frames.py`다. 이 폴더의 스크립트를 실행하면 폴더가 import 경로 맨 앞에 오므로, `select.py`가 있으면 파이썬 표준 모듈 `select`를 가려 `subprocess`·`asyncio`·HTTP 라이브러리가 깨진다.
- 영상별 지표 파일에는 설계 A5의 열 앞에 `reader`(gemini·oracle), 뒤에 `seconds`(초 단위 라벨 지표의 합산 가중치)를 더한다. 재현성 점검 결과는 `cond`에 `<조건ID>@repeat`로 적는다.
- 대조군의 경계 파일은 `left_s`·`right_s`에 경계 시각을 그대로 적는다(모델이 구간을 직접 내므로 불확실 범위가 없다).
- 합산 파일은 실제 판독이 `metrics/summary.csv`, 오라클이 `metrics/summary_oracle.csv`다.
