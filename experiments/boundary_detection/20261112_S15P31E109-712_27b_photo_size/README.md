# 27B에 주는 사진의 크기와 묶는 방법을 바꿔 재료 정확도 올리기 (S15P31E109-712, 마디 4-12)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json` · 실행 기록: `runs/20261113_run1/`(길마다 영상별 답, 포드 기록·로그)
- 읽는 순서: `pod/variants.py`(길별 사진 만들기와 판독 지시문 머리, 나머지는 `pod/app_flow.py`를 그대로 부름) → `pod/run_712.py`(포드 안에서 한 길을 23편에 한 편씩) → `pod/start.sh`(포드 시작: 입력 사진 받기, 27B vLLM, 길 나눠 맡기, 스스로 삭제) → `launch.py`(PC: 코드 올리기, 포드 만들기, 상태 보기) → `score_712.py`(4-7 `score.py`의 채점 함수를 그대로 불러 씀)
- `pod/app_flow.py`·`pod/app_prompts/`는 마디 4-7(master `…701_apifree_pipeline/pod/`)에서 바이트 그대로 복사했다.
- 볼륨 `f1fzlowvs2`의 `s15p31e109-712-27b-photo/`: `code/`, `out/<길>/seq/<영상>.json`, `logs_<포드>/`, `claim_<길>/`, `DONE_<길>`
- 다시 채점: `python score_712.py <WORK>`(WORK에 `out/<길>/seq/`, 선택으로 `pods.json`, `logs_*/`. `runs/20261113_run1/`의 `g6/`·`s1/`·`g4/`를 `out/` 아래로, `logs_p1/`을 그대로 두면 된다), 결과 표: `python tables.py score.json`
