# 지금 앱 방식의 편당 API 비용을 품질을 지키며 줄이는 길 재기 (S15P31E109-708, 마디 4-9)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json`
- 읽는 순서: `../20261112_S15P31E109-701_apifree_pipeline/pod/app_flow.py`(앱 흐름, 고치지 않고 씀) → `run_708.py`(네 길 실행) → `score_708.py`(채점)
- 실행: `python run_708.py <data.tar를 푼 폴더> runs/20261112_run1 --path a|b|c|d` (끝난 영상은 건너뜀, `runs/20261112_run1/<길>/STOP`이 있으면 멈춤)
- 채점: `python score_708.py runs/20261112_run1`
- 입력 사진: 볼륨 `f1fzlowvs2`의 `s15p31e109-701-apifree/data.tar`(마디 4-7과 같음)
