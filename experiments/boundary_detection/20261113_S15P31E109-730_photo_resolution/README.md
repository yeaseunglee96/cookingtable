# 사진 크기(448·720·1080)에 따른 지금 앱 방식의 재료 정확도와 비용 (S15P31E109-730, 마디 4-21)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json`
- 읽는 순서: `prep_730.py`(원본 영상 → 세 크기 사진) → `../20261112_S15P31E109-701_apifree_pipeline/pod/app_flow.py`(앱 판독 지시문, 고치지 않고 씀) → `run_730.py`(낱장 판독 호출, 40장씩 나누고 앞 조각 줄을 넘김) → `score_730.py`(채점)
- 사진 뽑기: `python prep_730.py <원본 영상 폴더> <frames>` (원본: 볼륨 `f1fzlowvs2`의 `s15p31e109-697-holdout/videos/`)
- 실행: `python run_730.py <frames> runs/20261113_run1 --path a|b|c`
- 채점: `python score_730.py runs/20261113_run1 runs/20261113_run1/frames_manifest.json`
