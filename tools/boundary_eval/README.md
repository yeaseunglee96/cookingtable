# 경계 F1 공용 평가기

저장된 예측 결과를 사람 검수 라벨과 비교해 경계 F1을 계산합니다. **모델을 호출하거나 다시 학습하지 않습니다.**

## 왜 만들었나요?

지금까지는 실험을 할 때마다 같은 평가 코드(`ai50_evaluate.py`, sha256 `e7454a94…`)를 run 폴더에 복사했습니다. 비교 스크립트도 매번 새로 썼습니다. 복사본은 30개가 넘었고, 참조 경계 수(예: 19개)를 코드에 직접 적어 둔 스크립트도 있었습니다. 그래서 같은 조건에서 비교한 것인지 확인하기 어려웠습니다.

이 도구는 기존 매칭 방식을 그대로 유지합니다. 그 대신 반복하던 세 단계를 한곳에 모았습니다.

1. **사람 검수 참조 불러오기:** `Dataset/manifest.csv`에서 CSV·review·audit 해시를 확인합니다. 구간마다 `reviewed: true`가 있는 영상만 참조로 씁니다. 하나라도 빠졌거나 해시가 다른 영상은 이유를 적고 제외합니다. 통과로 처리하지 않습니다.
2. **채점:** ±허용오차 안에서 예측 하나와 참조 하나를 가장 이른 순서로 짝짓고(earliest-feasible 최대 일대일 매칭), 모든 영상의 TP·FP·FN을 합쳐 micro F1을 계산합니다. 3초 이하 짧은 구간의 경계를 얼마나 놓쳤는지도 셉니다.
3. **조건 기록과 비교:** 결과마다 참조 해시, 평가기 해시, 허용오차, 집계 방식, 평가한 영상 목록을 남깁니다. 두 결과의 조건이 하나라도 다르면 `compare`가 차이를 계산하지 않고 이유를 보여 줍니다.

예측이 없는 영상은 0점으로 넣지 않습니다. `missing_prediction`에 따로 표시하고 집계에서 뺍니다.

## 사용법

저장소 루트에서 실행합니다. Python 3.10 이상 표준 라이브러리만 사용합니다.

```sh
python tools/boundary_eval/boundary_eval.py evaluate --predictions <예측.json> --out <run폴더>/boundary_eval.json
python tools/boundary_eval/boundary_eval.py compare <결과A.json> <결과B.json>
python -m unittest discover -s tools/boundary_eval -p "test_*.py"
```

`evaluate`는 이미 있는 결과 파일을 덮어쓰지 않습니다. `compare`는 비교할 수 있으면 종료 코드 0, 조건이 달라 비교를 거절하면 3을 반환합니다.

예측 파일 형식(`robotable.boundary-predictions.v1`):

```json
{
  "schema_version": "robotable.boundary-predictions.v1",
  "method": "contextual_exact_label_grid",
  "provenance": {"provider": "unknown", "source_run": "experiments/.../runs/agy-1fps-001"},
  "predictions": {
    "sha256-dccab305e722": {"boundaries_s": [5.0, 7.0, 10.0]},
    "sha256-03c4a9ca683f": {"segments": [{"start_s": 0, "end_s": 1, "label": "..."}]}
  }
}
```

`segments`를 넣으면 앞 구간과 라벨 문자열이 달라지는 시각을 예측 경계로 씁니다. 비슷한 말(동의어)은 합치지 않습니다. `provenance`는 받은 그대로 저장하고, 없으면 `unknown`으로 남깁니다.

## 기존 결과 재현 (회귀 테스트)

테스트는 이미 커밋된 결과 파일만 읽고, 아래 값을 다시 계산해 비교합니다.

| 고정 자료 | 확인 내용 |
|---|---|
| `20261026_S15P31E109-193_human_dev/runs/frozen_v3/results.json` | 사람 검수 16편, 참조 경계 286개. baseline·mobile의 영상별 3초 지표와 1·3·5초 micro 지표, 짧은 경계 누락 수가 저장값과 일치 |
| `20261027_S15P31E109-193_ai100_provenance/runs/dev107-fixed-v1/result.json` | 107초 개발 영상 참조 19개. 네 방법의 1·3·5초 지표가 일치(3초 F1: 문맥 유지 0.8485, 기본 0.5789, 경량 0.5000) |
| `20261027_S15P31E109-193_agy_context_1fps/runs/agy-1fps-001/contextual-label-draft.json` | 미검수 AI 초안 구간을 예측으로 넣었을 때 같은 0.8485(28/33)가 나옴. 이 초안은 참조로 쓰지 않음 |

## 한계

- 결과는 경계 **위치**가 맞았는지만 봅니다. 라벨 뜻이 맞았는지는 평가하지 않습니다.
- 16편은 이미 여러 번 본 개발 자료입니다. 이 도구의 숫자를 독립 최종 평가로 부르지 않습니다.
- 매칭은 최소 비용 정렬이 아닙니다. 짝지은 쌍의 시간 차이는 이 매칭 방식에서 나온 값입니다.
- AI100처럼 `reviewed: false`인 자료는 지금 불러오지 않습니다. 그런 자료를 참조로 쓰려면 별도 manifest와 참조 성격 표시가 필요합니다.
