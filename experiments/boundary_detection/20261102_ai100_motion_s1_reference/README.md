# AI100 움직임 학습 S1의 Luna 기준 재현도 (S15P31E109-376)

**결론:** 1fps CLIP ViT-B/16 임베딩에 4fps 흑백 프레임 차이·광류를 더해 LightGBM으로 학습한 S1은 시험 20클립에서 판정 "중간"이다. 위치 비율은 위쪽 기준 rr(같은 설정으로 다시 읽은 Luna 판독)로 잰 값이다.

- 위치 비율: 듬성 0.566 [0.403, 0.786], 자세히 0.689 [0.621, 0.760]
- 움직임 특징 효과: 출발점보다 전체 F1 +0.066, 임베딩만 학습한 것보다 +0.058
- 처리 시간: 10분 영상을 RTX 4050 Laptop에서 약 1분에 처리한다.

| 파일 | 내용 |
|---|---|
| `preregistration.md` | 사전 등록(질문·자료·지표·결정 규칙) |
| `results.md` | 결과 정리(rr 기준 주 값, b72 기준 보조, 처리 시간, 한계) |
| `pipeline.py` | 영상 → 1fps·4fps 추출 → 광류·CLIP → 특징 → LightGBM 강도 (375 코드 이식) |
| `prep.py` | AI100 129클립 공용 특징 만들기(`shared-data/ai100/`, 저장소 밖) |
| `run.py` | f5 `bench.py`로 개발 5겹 교차 검증 채점(`dev`)·시험 한 번(`test`) |
| `rescore_rr.py` | 같은 시험 예측으로 위쪽 기준만 rr로 바꿔 다시 계산 |
| `timing.py` | 10분 영상 처리 시간 3회 |
| `choice.json` | 시험 전에 고정한 강도 섞기 |
| `runs/` | `dev/`·`test/` 결과, `test/models/` 모델, `timing_10min.json` |

실행 순서(공용 venv `C:/Users/SSAFY/.venvs/robotable-ml`): `prep.py` → `run.py dev` → `choice.json` 커밋 → `run.py test` → `rescore_rr.py` → `timing.py runs/test/models/gbm_emb_motion_fine.txt runs/test/models/gbm_emb_motion_coarse.txt`.

f5 벤치마크 worktree(`20261102_ai100_luna_reference_benchmark`, 기준 커밋 5b9e45de)와 AI100 영상(LFS)이 필요하다. 설정값은 코드 상수로 두었다(`run.py` LAYERS·MIXES·SEED, `pipeline.py` PARAMS). AI100 라벨은 사람 검수 정답이 아니다(AI100 정책). 회사 정답 시트·소리는 쓰지 않았다.
