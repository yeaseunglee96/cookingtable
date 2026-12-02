# 9B를 Sonnet 판독으로 추가 학습해 재기 (S15P31E109-723, 마디 4-16)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json` · 답·학습 보고·포드 기록: `runs/20261113_run1/`
- 읽는 순서: `pod/train27.py`(4-15 학습 코드 그대로) → `pod/start_t.sh`(학습 포드) → `pod/merge9.py`·`pod/start_e.sh`(채점 포드: 합치기·vLLM·23편) → `pod/run_small.py`(4-13 그대로) → `score723.py`
- 그대로 가져온 것: 4-13의 `pod/app_flow.py`·`pod/app_prompts/`·`pod/run_pod.py`·`pod/run_small.py`·`score_701.py`·`from_697/`, 4-15의 `pod/train27.py`·`from_716/`(학습 자료 목록·해시·예제 만들기·4-15 PREREG)
- 볼륨 `f1fzlowvs2`의 `s15p31e109-723-9b-distill/`: `code/`, `logs_t/`, `logs_e/`, `out/train/`(어댑터·학습 보고), `out/d9/{seq,conc}/`
