# 유료 API 없이 Runpod 모델만으로 앱 처리 흐름 전체를 돌려 지금 방식과 견주기 (S15P31E109-701, 마디 4-7)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json`
- 읽는 순서: `pod/app_flow.py`(앱 서버 StepReader의 판독 → 단계 묶기 → 한국어 흐름을 옮긴 것) → `pod/prep_frames.py`(앱 휴대폰 조건 사진·묶음 사진) → `pod/run_pod.py`((가) 처리기 + 기본 2B, (나) 27B) → `run_c.py`((다) Sonnet, 구독 `claude -p`) → `score.py`(마디 1-카 채점 함수를 고치지 않고 씀)
- 포드: `pod/start_a.sh`(RTX 4090, master `tools/runpod_serving` 그대로 띄움), `pod/start_b.sh`(Qwen3.5-27B vLLM), 공통 틀 `pod/common.sh`. 재고 재시도: `launch_pods.py`
- 볼륨 `f1fzlowvs2`의 `s15p31e109-701-apifree/`: `code/`, `data.tar`(입력 사진 1,892장·묶음 사진), `out_a/`, `out_b/`, `out_c/`, `logs_a/`, `logs_b/`
- 실행 기록: `runs/20261112_run1/`(길마다 영상별 답, 포드 시간 기록·판, 포드 ID·가격)
- 다시 채점: `python score.py <WORK>` (WORK에 `data/manifest.json`, `out_a/`, `out_b/`, `out_c/`, `pods.json`. `runs/20261112_run1/`의 `a/`·`b/`·`c/`·`input_manifest.json`·`pods.json`을 그 이름으로 옮기면 된다)
