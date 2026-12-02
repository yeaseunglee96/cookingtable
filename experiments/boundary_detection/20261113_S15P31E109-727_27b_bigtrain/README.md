# 마디 4-20: 이전 수집 묶음과 회사 영상까지 더해 27B를 크게 학습하고 처음 보는 채널에서 재기 (S15P31E109-727)

- 실행 전 고정: [PREREG.md](PREREG.md) (모델 호출 전 push `290e942e40`)
- 결과: [results.md](results.md) — 전부 모델(141클립) 기준 ①③ 지킴·② 못 지킴(16편 0.475), 절반 → 전부 −0.026 → "이 종류의 영상은 이만하면 됐다"
- 읽는 순서: `count_videos.py`(영상 세기) → `prep727.py`(사진) → 4-15 `teach.py`(Sonnet 선생 답) → `make_train727.py`(4-15 자료 합치기·겹침 대조·예제·절반) → `pod/start727.sh`(학습·23편·잠근 59클립) → `agree.py`·`score727.py`(채점)
- 볼륨: `f1fzlowvs2`의 `s15p31e109-727-27b-bigtrain/`

```mermaid
flowchart LR
  A[video_count.json 188클립] --> B[prep727 사진]
  B --> C[Sonnet 선생 답 285회]
  C --> D[make_train727 141클립 877/462 예제]
  D --> E1[포드 full 학습 136분]
  D --> E2[포드 half 학습 73분]
  E1 --> F[23편 seq + 잠근 59클립 판독]
  E2 --> F
  E2 --> G[4-15 어댑터 합쳐 잠근 59클립]
  L[잠근 59클립 Sonnet 판독 59회] --> H[agree.py]
  F --> H
  G --> H
  F --> I[score727.py]
  H --> I
```
- 포드: 절반 `g5wyjlnw4f51uu`·전부 `h5i1q8hyfkb27g`(A100 80GB PCIe 시간당 2.09달러, 둘 다 스스로 삭제), 합 약 12.0달러. Sonnet 구독 판독 344회(실지출 0)
