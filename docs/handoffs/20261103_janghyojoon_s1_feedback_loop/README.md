# 인계 — S1 인코더 시험·Gemma 임베딩·피드백 루프·레시피 정답 (2026-11-03, 장효준)

**지금 상태: 모든 작업 결과가 각 브랜치에 push돼 있고, 로컬에만 남은 변경은 없다.** 다른 컴퓨터에서는 아래 「이어서 하기」대로 브랜치를 받고, `shared-data`(저장소 밖 자료)만 다시 만들면 이어서 돌릴 수 있다. MR은 아직 하나도 열지 않았다(코드 읽기 설명이 먼저 필요함).

작성: 장효준(에이전트 작성, Claude Code). 이 폴더의 `drafts/`에는 저장소 밖에만 있던 초안 4개를 복사해 두었다.

## 1. 오늘 결론 한눈에

| Jira | 브랜치 · 마지막 커밋 | 결론 |
|---|---|---|
| S15P31E109-395 | `exp/S15P31E109-395-temporal-head` · `63f67a2bec` | 시간 분할 모델(MS-TCN)은 LightGBM보다 **나쁨**(자세히 F1 −0.017) |
| S15P31E109-396 | `exp/S15P31E109-396-video-encoder` · `410898875b` | CLIP 대신 SigLIP2·DINOv2·V-JEPA 2를 써도 **같음**(자세히 +0.003, 구간 0 포함) |
| S15P31E109-400 | `data/S15P31E109-400-ai100-egemma` · `b0ad176b96` | AI100 129클립 **Gemma 임베딩 완료**(다섯 명 분담, LFS) |
| S15P31E109-402 | `exp/S15P31E109-402-feedback-loop` · 이 문서 커밋 | 피드백 루프 1~3판. 서비스는 **아래에서 위로** 제안. 듬성 층은 KTS를 못 넘음 |
| S15P31E109-404 | `data/S15P31E109-404-recipe-steps-ref` · `fc978d7ee4` | **레시피 단계 정답** 121클립. 다시 읽기 일치 ±2초 F1 0.62(개발) |

자세한 수치는 각 실험 폴더 README에 있다.
- `experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop/README.md` (1·2·3판)
- `experiments/boundary_detection/20261103_S15P31E109-404_recipe_steps_ref/README.md`

### 402·404 핵심 수치 (AI100 개발 10클립)

| | 위에서 아래로 2판 | 아래에서 위로 |
|---|---|---|
| 자세히 F1 (분당 8개 Luna 정답) | 0.319 | **0.677** |
| 듬성 F1 (분당 2개 Luna 정답) | **0.348** | 0.304 |
| 레시피 단계 정답 F1 (±2초, 천장 0.62) | 0.316 | 0.299 |
| 레시피 통과 (맥락 분석 2회 일치) | 8/10 | 9/10 |
| 10분 영상 처리 평균/최대 | 77/181초 | 86/103초 |

- 듬성 층 고르는 방법 다섯 가지(3판) 중 어느 것도 KTS 분당 2개를 유의하게 넘지 못했다. 듬성 F1 0.341, 레시피 정답 0.314다.
- 원인 추정: 단계 묶기의 입력(구간당 사진 3장 라벨)이 성기다. 레시피 정답은 1초 라벨로 만들었다.

## 2. 사용자 결정 (이 세션에서 받은 것)

다른 컴퓨터의 Claude 기억(memory)에는 이 결정들이 없으므로 여기 적는다.

- **임베딩은 EmbeddingGemma-2로 통일**(`google/embeddinggemma-2` 판 `f9972ac2…`, FP32, 이미지 토큰 280). 그다음 KTS(커널 시간 분할)로 경계를 낸다.
- 흐름은 **구간 확정 → 맥락 분석 → 라벨링 완료**다. 맥락 분석은 라벨 순서만 보고 레시피가 재구성되는지 판단한다(외부 레시피 글 없음). 안 되면 **그 구간에만** KTS 역치를 **한 단계씩** 낮추고, 단계마다 새 경계가 걸리는지 확인한다.
- 재라벨 30% 상한은 쓰지 않는다. 다음 루프 실행부터 다음 두 가지를 넣는다(설계 초안 4절).
  - **맴돌기 금지**: 나눈 경계를 다시 합치지 않는다. 같은 문제를 다시 짚으면 사람 확인으로 보낸다.
  - **시간 상한**: 영상당 추가 처리 시간으로 막는다.
- 루프 안 라벨 VLM은 **Luna 헤드리스**다(Codex `gpt-6-luna`, API가 아니라 `codex exec`, 앞 구간 요약을 넘김). 첫 시험은 개발 10클립이다.
- 서비스 방향은 위에서 아래로와 아래에서 위로를 **둘 다 시험**하고 정한다(2판에서 함). 듬성 층 개선 → 레시피 정답 만들기까지 진행했다.
- 기존 원칙(그대로): 사람 기준 비중 금지, 회사 정답 시트는 근거 아님, S1에 소리 신호 안 씀, AI100 시험 20클립은 방법 고르기에 쓰지 않음, LFS는 받기 전에 사용자에게 묻기, 유료 호출·RunPod은 승인 필요, Luna 헤드리스 호출은 사용자 결정으로 진행(약관 회색 지대 기록).

## 3. 이어서 하기 (다른 컴퓨터)

### 3-1. 폴더 배치

코드는 작업 폴더 경로를 `C:/Users/SSAFY/Desktop/robotable_hj_workspace`로 고정해 둔 곳이 있다(`loop.py`의 `WS`, `make_ref.py`의 `WS`). 같은 경로에 두거나 그 줄을 고친다.

```
robotable_hj_workspace/
├─ S15P31E109/                    팀 저장소 원본 체크아웃
├─ S15P31E109-402-loop/           exp/S15P31E109-402-feedback-loop
├─ S15P31E109-404-recipe/         data/S15P31E109-404-recipe-steps-ref
├─ S15P31E109-400-egemma/         data/S15P31E109-400-ai100-egemma (Gemma 임베딩 LFS)
├─ S15P31E109-luna-ref-bench/     exp/S15P31E109-376-luna-reference-benchmark (f5 채점·정답)
└─ shared-data/                   저장소 밖 자료(아래 3-3)
```

```bash
cd robotable_hj_workspace/S15P31E109
git config filter.lfs.smudge "git-lfs smudge --skip -- %f"     # LFS는 받지 않고 시작(받기 전에 사용자에게 묻기)
git fetch origin
git worktree add ../S15P31E109-402-loop exp/S15P31E109-402-feedback-loop
git worktree add ../S15P31E109-404-recipe data/S15P31E109-404-recipe-steps-ref
git worktree add ../S15P31E109-400-egemma data/S15P31E109-400-ai100-egemma
git worktree add ../S15P31E109-luna-ref-bench exp/S15P31E109-376-luna-reference-benchmark
```

### 3-2. 환경

- Python 가상환경: `pip install "sentence-transformers[image]>=6" "transformers>=5" imageio-ffmpeg pillow numpy lightgbm`, CUDA torch. 이 컴퓨터는 `C:/Users/SSAFY/.venvs/robotable-ml`(torch 2.11+cu128, transformers 5.22, sentence-transformers 6.2)를 썼다.
- Codex CLI 로그인(`codex exec`가 되는지 확인). Luna 호출은 `node %APPDATA%/npm/node_modules/@openai/codex/bin/codex.js exec`로 부른다.
- glab은 다시 로그인하지 않는다(토큰 공유). 실행 전에 `GITLAB_TOKEN`을 비운다.

### 3-3. 저장소 밖 자료 (`shared-data/`) 다시 만들기

| 자료 | 쓰는 곳 | 만드는 법 |
|---|---|---|
| Gemma 임베딩 129개 | 402 `loop.py`(`EGEMMA_DIR`) | 400 브랜치 `emb/*.npy`를 LFS로 받는다(약 220MB, **사용자에게 먼저 묻기**): `git lfs pull --include="experiments/boundary_detection/20261103_S15P31E109-400_ai100_egemma/emb/*" --exclude=` |
| `shared-data/ai100/frames_1fps_640/<클립>/%05d.jpg` | 402 구간 라벨 사진 | AI100 원본 영상(LFS, 묻고 받기)에서 `ffmpeg -i video.mp4 -vf "fps=1:round=near,scale=640:-2" -q:v 4 -start_number 0 %05d.jpg` |
| `shared-data/ai100_370/.../ai100_b120w448_v4f/<클립>/labels.json` | 404 정답 입력 | `origin/exp/S15P31E109-370-ai100-grid-relabel`에 129개 커밋돼 있다. 그 브랜치의 `experiments/boundary_detection/20261101_S15P31E109-370_ai100_grid_relabel/`을 이 경로로 받는다 |
| f5 정답·분할 | 402·404 채점 | 3-1의 `S15P31E109-luna-ref-bench` worktree(`runs/ref/reference_boundaries.json`, `split.json`) |

### 3-4. 다시 돌리는 명령 (결과는 이미 커밋돼 있어 다시 돌릴 필요는 없음)

```bash
cd S15P31E109-402-loop/experiments/boundary_detection/20261103_S15P31E109-402_feedback_loop
LOOP_RUN=dev10_v2 python loop2.py run bu        # 아래에서 위로, 10클립 약 10분
LOOP_RUN=dev10_v2 python loop2.py score
cd S15P31E109-404-recipe/experiments/boundary_detection/20261103_S15P31E109-404_recipe_steps_ref
python make_ref.py agree && python score402.py
```

## 4. 남은 일

| 우선 | 할 일 | 메모 |
|---|---|---|
| 1 | ~~단계 묶기 입력을 촘촘하게~~ **끝(11/4)**: KTS 분당 2개를 넘지 못함(±2초 0.309 vs 0.314). 정답이 판독에 크게 기댐(370 판독으로 묶으면 0.418) | 실험 README 「4판」. 다음 후보: 판독에 덜 흔들리는 듬성 정답(다시 읽기 여러 번에서 겹치는 경계만 사용, 팀 결정) |
| 1-1 | ~~Luna 단계에 경계 시각 맞추기 섞기~~ **끝(11/4 5판, SSAFY PC)**: 효과 없음. 30클립(개발 10 + 새 20)에서 KTS 분당 2개를 못 넘음(±2초 −0.039). 화면 변화 쪽으로 옮기면 더 나빠짐. 덩어리(구간 F)는 30클립에서 Luna 묶기가 나음(+0.063)이나 새 20클립만으로는 기준 미달(+0.045, −0.004~+0.101) | 실험 README 「4판 사후 분석」「5판」. 다음 후보(미등록): 긴 단계 안에만 KTS 경계 더하기, 묶기 단계 수를 정답 밀도에 맞추기 |
| 1-2 | ~~긴 단계 안에 KTS 경계 더하기~~ **끝(11/4 6판, SSAFY PC)**: 새 개발 20클립에서 효과 없음(±2초 −0.054). 덩어리는 Luna 묶기가 KTS보다 나음이 새 20클립(+0.047)·50클립(+0.058)에서 섬. 듬성 층 ±2초로 KTS를 넘는 방법은 아직 없음 | 실험 README 「6판」. 다음: 판독에 덜 흔들리는 정답 또는 사람 단계 경계 몇 클립(팀 결정) |
| 1-3 | ~~단계 경계 주변 1초 다시 읽기~~ **끝(11/4 7판)**: 실패(±2초 −0.109). 지시문의 "모두 뒤 단계면 첫 초" 규칙 때문에 42%가 창 맨 앞을 고름. 회사 지표로도 Luna 묶기는 놓치는 경계가 많은 것이 약점(정답→가장 가까운 예측 12.9초 vs KTS 5.3초) | 실험 README 「7판」. 다시 하려면 대칭 창과 앞뒤 초를 함께 묻는 지시문, 새 사전 등록 |
| 2 | 루프 다음 판에 맴돌기 금지·시간 상한 넣기 | 설계 초안 4절 |
| 3 | 2판 같은 설정 재실행(맥락 분석 답 흔들림 확인) | 결정 전 확인용 |
| 4 | 395·396·400·402·404 MR | 코드 읽기 설명(docs/code-reading-standard.md) 먼저. 395 브랜치는 376 브랜치 위에 있음. 병합은 승인 범위 밖 |
| 5 | 진성 님 DB 설계안 Draft MR !330 검토 요청(쪽지 11/3 17:01) | DB 담당 세션이 맡던 건 |
| 6 | 방향 메모(`drafts/20261103_s1_direction_note.md`) v4 동사 수 표기 확인 | 표에 "고정 34개 + 손 없음·쉼"으로 적혀 있음. v4f 목록은 38단어(35 + idle·none·other). 고칠지 사용자 답 없음 |
| 7 | 11/2 남은 일: FLORA 부탁(진성 님 S15P31E109-387) 답장, IVN 참고, 판단 문서 문구, 자료 정리·LFS | 답장 초안은 방향 메모에 있음, 미발송 |

## 5. 이 폴더의 초안 (저장소 밖에만 있던 것)

| 파일 | 내용 |
|---|---|
| `drafts/20261103_vlm_feedback_loop_design.md` | 피드백 루프 설계 초안(사용자 결정 반영, 맴돌기 금지·시간 상한 포함) |
| `drafts/20261103_s1_direction_note.md` | S1 방향 메모(FLORA 보류, v1~v4f 규칙 변천, 손동작 선택 이유, F1 단독 지표 반대) |
| `drafts/20261103_ai100_overview.md` | AI100 개요 |
| `drafts/영상 구간 라벨링 모델 증류 계획.md` | RunPod 300달러·6명·10일 증류 계획 조사 보고서(약관 부록 포함) |
