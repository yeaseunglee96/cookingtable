# Sonnet 판독으로 학습한 27B를 양자화해 모든 영상을 120초 안에 더 싼 GPU로 돌리기 (S15P31E109-725, 마디 4-18)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json` · 다시 채점: `python score725.py <WORK>`(WORK에 `out_w4/w4/`·`out_fp8/fp8/`·`pods.json`)
- 읽는 순서: `pod/merge.py`(4-15 어댑터를 bf16 27B에 합침) → `pod/quant_w4.py`((나) 4비트 W4A16) → `pod/start_a.sh`(포드 A: 합치기·4비트 만들기·(가) FP8 채점) → `pod/start_b.sh`(포드 B: (나) 채점) → `pod/conc4.py`(동시 4건 참고값) → `launch725.py`(포드 만들기) → `score725.py`(채점)
- 4-7 코드(`../20261112_S15P31E109-701_apifree_pipeline/`의 `app_flow.py`·`run_pod.py`·`score.py`)를 고치지 않고 쓴다. 포드에서는 볼륨의 4-7 포드 사본을 복사한다.
- 볼륨 `f1fzlowvs2`의 `s15p31e109-725-27b-distill-quant/`: `code/`, `logs_a/`, `logs_b/`, `out_a/`, `out_b/`(4비트 판은 `tmp_w4/`에 잠시 두고 지움)
