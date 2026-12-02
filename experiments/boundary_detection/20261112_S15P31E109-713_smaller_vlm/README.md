# 27B보다 작은 사진·영상 특화 공개 모델을 같은 자로 재기 (S15P31E109-713, 마디 4-13)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json` · 답과 포드 기록: `runs/20261112_run1/`
- 읽는 순서: `pod/run_small.py`(후보 하나로 23편, 4-7의 `run_pod.py`·`app_flow.py`를 그대로 씀) → `pod/start_s.sh`(포드: 설치·모델 받기·후보마다 vLLM 띄우기) → `launch_pods.py`(재고 재시도, 2달러 초과 포드 하나 규칙) → `score_small.py`(4-7 채점 `score_701.py`를 import)
- 4-7에서 바이트 그대로 가져온 것: `pod/app_flow.py`, `pod/app_prompts/`, `pod/run_pod.py`, `score_701.py`, `from_697/`, `from_701/score_701.json`(4-7 채점 결과, 참고용)
- 볼륨 `f1fzlowvs2`의 `s15p31e109-713-smallvlm/`: `code/`, `logs_a/`, `logs_b/`, `out/<후보>/{seq,conc}/`
- 다시 채점: `python score_small.py <WORK>` (WORK에 `out/`, `logs_a/`, `logs_b/`, `pods.json`)
- 장부 요약: 브랜치 `docs/S15P31E109-563-experiment-tree`의 `docs/experiment-tree/20261111/node_4-13_smaller_vlm.md`
