# 20261113_S15P31E109-762_train_video_diversity

실험 나무 가지 `6` "학습 영상이 다양한지 먼저 확인하기"의 마디 `6-1`(Jira S15P31E109-762).
지금 가진 학습 영상 455클립에 Claude Sonnet으로 종류 꼬리표를 붙여 쏠림을 재고, 마디 4-20의 붕괴 원인을 선생 답에서 찾고, 앞으로의 학습 자료 선별 기준을 만들었다.

- 먼저 읽을 것: `results.md`(결론·수치), `SELECTION_RULES.md`(학습 전 확인 목록), `PREREG.md`(실행 전 고정)
- 자료: `clips.json`(대상 목록), `tags.jsonl`(꼬리표), `analysis.json`(집계), `teacher_empty.json`·`eval_empty.json`(선생 답·채점 답 빈칸), `recommended_train_set.json`(권장 학습 묶음 123클립)
- 다시 돌리는 순서: `build_list.py` → `make_sheets.py`·`make_sheets_epic.py` → `classify.py`(`loop_classify.py`) → `recheck_pick.py`·`classify.py --only` → `teacher_empty.py`·`eval_empty.py` → `analyze.py` → `perm_baseline.py` → `select_set.py`
- 볼륨: `f1fzlowvs2`의 `s15p31e109-762-diversity/`(`sheets762.tar` 묶음 사진, `raw762.tar` Sonnet 원답). 크기·해시는 `volume_uploads.jsonl`
