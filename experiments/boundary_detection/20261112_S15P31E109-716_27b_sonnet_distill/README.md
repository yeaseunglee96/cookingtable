# Sonnet 판독을 정답 삼아 27B를 추가 학습해 재료 정확도 올리기 (S15P31E109-716, 마디 4-15)

- 실행 전 고정: [PREREG.md](PREREG.md) · 결과: [results.md](results.md) · 채점 값: `score.json` · 다시 채점: `python score716.py runs/20261112_run1/out_b/seq runs/20261112_run1/pod.json`
- 읽는 순서: `prep_train.py`(학습 클립의 앱 조건 사진·겹침 확인) → `teach.py`(Sonnet 판독 = 선생 답) → `make_examples.py`(학습 예제) → `pod/train27.py`(LoRA 학습·합치기) → `pod/start.sh`(포드 전체 흐름, 채점은 4-7 `run_pod.py` 그대로) → `launch.py`(포드 만들기)
- 4-7 코드(`../20261112_S15P31E109-701_apifree_pipeline/`의 `pod/app_flow.py`, `pod/prep_frames.py`, `pod/run_pod.py`, `run_c.py`, `score.py`)를 고치지 않고 불러 쓴다.
- 볼륨 `f1fzlowvs2`의 `s15p31e109-716-27b-sonnet-distill/`: `code/`, `train_data.tar`, `clips/`, `out/`, `logs/`

## 흐름

```mermaid
flowchart LR
  A[AI300 65클립<br/>잠근 채널 제외] --> B[prep_train.py<br/>앱 조건 사진 12,030장]
  B --> C[teach.py<br/>Sonnet 판독 195회]
  C --> D[make_examples.py<br/>예제 422개]
  D --> E[pod/train27.py<br/>27B LoRA 66.6분]
  E --> F[합친 27B + 4-7 run_pod.py<br/>23편 한 편씩]
  F --> G[score716.py<br/>16편 0.550→0.771]
```
