# 재료 투입 v3: 전역 문맥 관점과 두 관점 교차 확인

Jira: 실행 당시 키 없음 · 소급 공유 [S15P31E109-171](https://ssafy.atlassian.net/browse/S15P31E109-171) · 분석 연결 [S15P31E109-139](https://ssafy.atlassian.net/browse/S15P31E109-139)

[20261021_adding_event_toward90](../20261021_adding_event_toward90/README.md)의 후속이다. 무음 조리 영상에서 재료(기름·소스·양념·물 포함)가 팬·냄비에 들어가는 시각과 재료 이름을 Gemini로 찾는다. Gemini 호출·클립 생성·채점 함수는 toward90의 `run.py`와 `evaluate.py`(평가 v2)를 그대로 가져다 쓰며, Gemini 설정이 같은지 `run.py`가 `assert`로 확인한다.

## 방법

| 방법 | 설명 |
|---|---|
| `b1_default` | 1fps 12장 묶음, 기본 해상도(VLM 단독 기준선) |
| `a05_low` | 0.5fps 12장 묶음, LOW 해상도 |
| `g05` / `g025` | 영상 전체 프레임(0.5 / 0.25fps, 384px, LOW)을 한 호출에 넣고 레시피를 처음부터 따라가며 투입 순간을 모두 보고 |
| **`ens_a05_g025`** (주 방법) | `a05_low`와 `g025`의 예측이 ±3초 안에서 일치하면 확정(재료 이름은 a05). 한쪽에만 있으면 ±4초 클립(4fps, 원본 시각 표시)으로 `{"added": true/false}`를 다시 묻고 true만 채택 |
| `ens_a05_g05` (보조) | 두 번째 관점만 `g05` |

모델은 `gemini-3.8-flash`, thinking medium, temperature 0이다. 프롬프트는 `config.yaml`에 있다.

## 분할과 동결

- dev 22편: 앞선 세 실험에서 라벨·결과를 본 영상. holdout 10편: Dataset 32편 중 나머지(라벨 개수 외 미열람). 9편은 dev 영상과 같은 원본 유튜브 영상의 다른 구간이라 독립 표본이 아니다(`split.yaml`).
- `FREEZE_holdout.txt`(2026-10-22 09:25)에 `run.py`·`config.yaml`·`split.yaml`과 toward90 `run.py`·`evaluate.py`의 SHA-256, 주·보조 방법을 고정했다. holdout 실행 직전에 다섯 해시가 모두 일치함을 확인했다.

## 결과 (동결 평가 v2, 정답: Dataset 개인 사람 검수 라벨의 Adding 구간)

| 방법 | dev 22편 시간 / 카테고리 / 엄격 / 정밀도 하한 | holdout 10편 시간 / 카테고리 / 엄격 / 정밀도 하한 | 토큰 / 영상 1분 (dev · holdout) |
|---|---|---|---|
| b1_default | 0.964 / 0.892 / 0.676 / 0.725 | 0.979 / 0.830 / 0.553 / 0.402 | 69,420 · 70,593 |
| a05_low | 0.928 / 0.899 / 0.719 / 0.796 | 0.915 / 0.745 / 0.511 / 0.427 | 9,843 · 10,251 |
| g05 | 0.942 / 0.885 / 0.640 / 0.774 | 0.979 / 0.872 / 0.574 / 0.423 | 9,214 · 8,962 |
| g025 | 0.849 / 0.770 / 0.597 / 0.704 | 0.936 / **0.894** / **0.660** / **0.568** | 4,856 · 4,936 |
| ens_a05_g05 | 0.964 / 0.928 / 0.741 / 0.787 | 0.979 / 0.851 / 0.553 / 0.430 | 19,803 · 21,261 |
| **ens_a05_g025** | 0.950 / 0.921 / 0.741 / 0.790 | **0.979** / 0.851 / 0.596 / 0.435 | 15,564 · 18,502 |

- 정답 투입은 dev 139개, holdout 47개다. holdout은 레시피 단계 수준 라벨(분당 경계 약 2개)이라, 주 방법 미매칭 83개 중 40개가 `add`로 시작하지 않는 투입 구간("Season…", "coat the wok"), 37개가 같은 투입 구간 안 추가 재료였다. 정밀도 하한 하락에는 라벨 표기의 영향이 크다.
- holdout에서는 g025 단독이 주 방법보다 재료 이름·정밀도가 좋았다. 로보터블 정답 재채점과 S1 방법 비교는 [S15P31E109-139 REPORT](../20261022_S15P31E109-139_segmentation_toward90/REPORT.md)에 있다.

## holdout 실행 경위 (`runs/holdout_v3`)

- 2026-10-22 09:25 다른 세션이 네 방법을 병렬 실행하려 했으나 변수 설정이 백그라운드 서브셸에 묶여 `b1_default`만 실제로 실행됐다(나머지 세 명령은 빈 변수로 즉시 실패, 로그 없음).
- 10:05 같은 동결 코드로 `a05_low`·`g05`·`g025`를 실행했고 이어 두 앙상블을 실행했다. 모든 방법 10편 완료.
- 앙상블 확인 호출 2건(영상 `379f8c1ca4fe`, check 2)이 요청 시점 48바이트 빈 클립으로 HTTP 400을 받았다. `run.py`의 재개 기능으로 그 2건만 재시도(`a1`)했고 원래 실패 기록(`a0`)은 `runs/holdout_v3/calls/`에 보존했다. 재시도 후 실패 0건.

## 재현

```sh
$env:TOWARD90_CACHE = "<저장소 밖 캐시 폴더>"
python run.py chunks   --split holdout --run <id> --method a05_low --env "<비공개 .env>"
python run.py global   --split holdout --run <id> --method g025    --env "<비공개 .env>"
python run.py ensemble --split holdout --run <id> --method ens_a05_g025 --env "<비공개 .env>"
python run.py score    --split holdout --run <id>
```

dev의 `a05_low`·`b1_default`는 toward90 실행의 응답을 재사용한다. 로그(`*.log`)는 저장소 규칙에 따라 커밋하지 않는다.
