# S15P31E109-428 · 영상 전체에서 S1 지점 좌우 마진과 일정 간격의 라벨 의미 일치 비교

> **정정 (2026-11-09):** S1 지점이 같은 장수 일정 간격보다 낫다는 판단은 S1 지표(경계 시각 F1)에 기댄 것이라 철회한다. ±2초 재채점과 [S15P31E109-513](../20261109_S15P31E109-513_s2_summary_loop/README.md)에서 둘은 구별되지 않았다.

S1 분할 지점 좌우를 몇 초씩 잘라 보내야 적은 사진으로 정답 라벨과 뜻이 같은 S3 라벨이 나오는지를, 같은 사진 수의 일정 간격과 비교했다. 기준점은 1초마다 전부 판독한 결과다. AI100 시험 20클립(팀이 -376부터 쓰는 목록)을 처음부터 끝까지 썼다(-399는 앞 120초, -408은 120초 이후만 봤다).

**결과(제안, 팀 결정 전):** 동작 묶음 채점으로 보면 단계 일치율은 8초마다(사진 12.7%)까지 1초마다와 구별되지 않고 10초마다에서 떨어졌다(−0.099). 4초 미만 짧은 구간 재현율은 2초마다부터 0.11 넘게 떨어졌다. S1 지점(마진 없음)을 8초 간격·중간점에 더하면 같은 장수 일정 간격보다 짧은 구간 재현율이 +0.015~+0.046 높은 쪽이었으나 기준상 4쌍 모두 구별 안 됨. 처음 사전 등록한 라벨 문장 유사도는 같은 말을 다른 낱말로 쓴 라벨을 가르지 못했다. 보고서: [`report/body.md`](report/body.md) · [`report/body.html`](report/body.html) · 추가 실험 요약 [`ext_results.md`](ext_results.md) · 무엇이 문제였고 왜 바꿨는지 [`decisions.md`](decisions.md)

- 판독기: -399 `read_luna.py`(Luna `gpt-6-luna`, 추론 medium, 정답 생성과 같은 recipe-stage-events-v1 지시문, 480p·64장 묶음)
- S1: -400 EmbeddingGemma-2 임베딩 + KTS(-399 `s1_full.py`와 같은 함수), 129클립 전체 길이
- 주 지표: 1초마다 정답 라벨과 판독 라벨의 문장 임베딩(`all-MiniLM-L6-v2`) 코사인 유사도. 보조: 바닥(라벨 시간 섞기) 대비 상승
- 정답: AI100 `labels.ai.csv`(Gemini 생성, 사람 검증 완료는 사용자 확인, 개별 플래그 `reviewed:false`)
- 사전 등록: [`preregistration.md`](preregistration.md)(정정 10~12절 포함)

| 파일 | 내용 |
|---|---|
| `s1_full.py` → `runs/s1_full/` | 129클립 전체 길이 S1 지점. -399의 108클립과 모두 같은 값 |
| `coverage.py` → `runs/coverage/` | 호출 0 커버리지와 토큰 추산 |
| `prepare.py`, `make_selections.py` | 480p 1fps 사진 추출(`cache/`, 커밋 안 함), 조건별 보낼 초(`selections/`) |
| `run_read.py` → `runs/{dev_pilot,test}/` | Luna 판독. 클립·조건별 호출 기록과 `segments.json` |
| `score.py`, `verdict.py` | 라벨 문장 유사도 채점과 처음 판정. `runs/test/{scores.csv, summary.csv, verdict.json}` |
| `score_lex.py`, `lexicon.json` | 동작 묶음 사전 채점(단계 일치율·짧은 구간 재현율). `runs/test/lex/` |
| `make_selections_ext.py`, `run_ext.sh` | 사전 등록 13절 추가 실험(5~10초 간격, 8초 + S1 지점, S1 지점 + 중간점) |
| `report/` | 보고서 원고·HTML·그림(`make_figures.py`) |

`runs/test/`에는 사용량 한도 전까지 읽은 시험 20클립 밖 클립과 안전 프레임 없는 S1 조건의 판독도 남아 있다. 판정에는 쓰지 않았다(사전 등록 12절). `verdict.py`가 `eval_clips.json`의 20클립만 골라 채점한다.
