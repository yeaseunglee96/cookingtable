# AI100 재라벨 인계 — P2·P3 (v3+장부)

이 문서 하나만 읽고 실행할 수 있게 썼습니다. 받은 사람의 AI 에이전트(Claude Code·Codex 등)에게 이 파일을 그대로 읽히면 됩니다.

- Jira: S15P31E109-193 (기록은 조율 세션이 합니다. 받은 사람이 Jira 상태를 바꾸지 않습니다)
- 기준 브랜치: `exp/S15P31E109-193-context-rules-pilot` (이 문서가 들어 있는 커밋)
- 실험 폴더(아래 `EXP`): `experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/`
- 배정표: `EXP/runs/ai100-rest-v3/assignment.json` (version 2, 이름·이유 기록)

| 사람 | 담당 | axMap 이름 | 원본 | 클립 | 1fps 표본 | 묶음(요청) 수 |
|---|---|---|---:|---:|---:|---:|
| P2 | 모진성 | `ahwlstjd57` | 22 | 24 | 20,519 | 654 |
| P3 | 이예승 | `yeaseung-lee` | 23 | 23 | 20,459 | 652 |

예상 토큰은 묶음당 약 12~13만입니다(agy가 보고한 값이며 청구액이 아닙니다). 한 사람당 약 8,000만~8,500만 토큰입니다. 근거는 v3 41묶음의 중앙값 약 12만, 장부 조건 3묶음의 평균 12.4만입니다. 할당량이 먼저 바닥날 가능성이 높습니다. 10/28 01:28에 할당량이 소진된 기록이 있습니다.

## 1. 하는 일 한 줄

자기 몫 클립을 1초에 1장씩 끊고, 32장(+앞 묶음 겹침 2장)씩 묶어 agy(Gemini 3.8 Flash Medium)에게 동작 라벨 초안을 받습니다. 결과는 **AI 초안**이며 사람 검수가 아닙니다.

## 2. 준비물

| 항목 | 확인 명령 | 이 PC에서 확인한 값 |
|---|---|---|
| Antigravity CLI(agy) | `agy --version` | 1.4.8, 설치 위치 `%LOCALAPPDATA%\agy\bin\agy.exe` |
| agy 모델 목록 | `agy models` | `gemini-3.8-flash-medium` 포함 |
| Python | `python --version` | 3.12.10 |
| imageio_ffmpeg | `python -c "import imageio_ffmpeg; print(imageio_ffmpeg.__version__)"` | 0.6.0 (`pip install imageio-ffmpeg`) |
| Git LFS | `git lfs version` | 3.7.1 |

- **agy 설치 방법: 미확인.** 이 PC에는 이미 깔려 있어서 설치 절차를 확인하지 못했습니다. 설치 후 `agy install`(환경 경로 설정 하위 명령)이 있다는 것만 도움말로 확인했습니다.
- **agy 로그인 방법: 미확인.** 처음 한 번 `agy`를 대화형으로 실행해 계정 로그인을 마친 뒤, `agy models`가 목록을 돌려주면 준비된 것으로 봅니다.
- `agy`는 PATH에 있어야 합니다. 스크립트가 `agy`라는 이름으로 실행합니다.

## 3. 자기 몫 클립 받기

원본 영상은 Git LFS에 있습니다. 전부 받지 말고 자기 몫만 받습니다. 아래 목록이 전체이고, `prepare --dry-run`이 아직 없는 파일의 명령을 다시 출력합니다.

```sh
git fetch origin
git switch -c exp/S15P31E109-193-ai100-relabel-P2 origin/exp/S15P31E109-193-context-rules-pilot   # P3는 -P3
cd experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot
python ai100_rest_v3.py prepare --person P2 --dry-run      # missing_media 개수와 받을 명령 출력
```

클립별 명령 전체는 맨 아래 부록 A(P2)·부록 B(P3)에 있습니다. 저장소 루트에서 실행합니다. 여러 개를 한 번에 받으려면 `--include`에 쉼표로 이어 붙입니다.

## 4. 실행

```sh
cd experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot
python ai100_rest_v3.py prepare --person P2 --dry-run          # missing_media 0 확인
python ai100_rest_v3.py selfcheck --person P2                  # 모델 호출 없이 준비~첫 묶음 입력·경로 길이·정지 규칙(가짜 agy 결과) 점검, "selfcheck": "OK" 확인
python ai100_rest_v3.py prepare --person P2                    # selection.json·protocol.json 고정
python ai100_rest_v3.py parallel --person P2 --workers 3 --budget-tokens 80000000
python ai100_rest_v3.py progress --person P2                   # 진행 확인(모델 호출 없음)
```

- `--workers`는 동시에 띄울 agy 세션 수입니다. 기본은 3이고, 본인 PC와 할당량에 맞게 1~3으로 정합니다. 콘솔 1개 기준으로 시간당 약 300~450표본, 3개면 약 900~940표본입니다(P1에서 측정).
- `--budget-tokens`는 처음 실행할 때만 꼭 넣습니다. 묶음을 보내기 전에 18만 토큰을 먼저 예약하고, 쓴 양 + 열린 예약 + 새 예약이 한도를 넘으면 보내지 않고 `STOP`을 만듭니다. 값은 조율 세션과 정합니다. 위 80000000은 예시입니다.
- 다시 시작할 때는 같은 `parallel` 명령을 씁니다. 이미 검증된 묶음은 건너뜁니다.
- 멈추려면 `EXP/runs/ai100-rest-v3/P2/STOP` 파일을 만듭니다. 처리 중인 묶음은 끝까지 받고 멈춥니다.
- `STOP`이 생겨 있으면 이유(파일 내용)를 확인한 뒤, 지우지 말고 `STOP-<이유>-<날짜>.json`으로 이름을 바꾸고 다시 시작합니다.

### 복구: d4b068023 이전 코드로 prepare한 경우 (2026-10-28 수정)

- **증상:** 커밋 d4b068023까지의 `prepare`는 selection.json의 클립 목록(`originals`)을 숫자로 덮어썼습니다. 그래서 `parallel`의 worker와 `progress`가 `TypeError: 'int' object is not iterable`로 멈춥니다. 이때 모델 호출과 토큰 사용은 0입니다.
- **복구 원칙:** 잘못 준비된 파일은 지우지 말고, 하위 폴더로 옮겨 보존한 뒤 다시 준비합니다. `protocol.json`이 남아 있으면 `prepare`가 `Already prepared`로 거부하는데, 옮기면 이 거부도 풀립니다.

Git Bash (P3 예시, P2는 경로의 P3을 P2로):

```sh
git pull --ff-only            # 수정 커밋 받기 (자기 결과 브랜치라면: git merge --ff-only origin/exp/S15P31E109-193-context-rules-pilot)
cd experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/runs/ai100-rest-v3/P3
mkdir failed-prepare-20261028
for f in selection.json protocol.json progress.json budget.json budget-state.json budget-set-*.json coordinator-*.json worker-w*.json worker-w*.log parallel.log STOP; do [ -e "$f" ] && mv "$f" failed-prepare-20261028/; done
ls clips 2>/dev/null && echo "clips/가 있으면 지우지 말고 조율 세션에 알릴 것"
cd ../../..
python ai100_rest_v3.py selfcheck --person P3
python ai100_rest_v3.py prepare --person P3
python ai100_rest_v3.py parallel --person P3 --workers 2 --budget-tokens 2000000
```

PowerShell (같은 폴더에서):

```powershell
New-Item -ItemType Directory failed-prepare-20261028
Get-ChildItem -Name selection.json,protocol.json,progress.json,budget.json,budget-state.json,budget-set-*.json,coordinator-*.json,worker-w*.json,worker-w*.log,parallel.log,STOP -ErrorAction SilentlyContinue | ForEach-Object { Move-Item $_ failed-prepare-20261028 }
```

- `budget.json`도 옮기므로, 다시 시작할 때는 `--budget-tokens`를 다시 붙입니다.
- `failed-prepare-20261028/`은 기록으로 남깁니다. 결과를 커밋할 때 함께 넣어도 됩니다.

### 복구 2: 경로 길이 때문에 거절된 경우 (2026-10-28 수정)

- **증상:** 545d4fd9d까지의 코드는 임시 파일 이름(`<이름>.<pid>.<ns>.tmp`)이 길었습니다. 그래서 Windows `LongPathsEnabled=0` PC에서 경로가 260자를 넘으면, agy 응답이 정상이어도 `FileNotFoundError ... .tmp`로 거절됐습니다. 2번 거절된 클립에는 `blocked.json`이 생깁니다.
- **수정:** 임시 파일 이름을 짧게 바꿨습니다(`.w<pid>.tmp`). `prepare`·`parallel`·`selfcheck`는 실행 폴더에서 생길 수 있는 가장 긴 경로를 먼저 계산하고, 259자를 넘으면 보내기 전에 멈춥니다.
  - 예: `C:\Users\SSAFY\Desktop\wt_p3`이면 최대 248자로 통과합니다.
  - worktree 경로가 39자를 넘는 PC는 더 짧은 위치로 옮기거나 긴 경로를 켭니다.
- **재시도 명령 `unblock`:** 거절 원인이 **우리 코드였을 때만** 씁니다.
  - 거절 기록은 `rejected/codefault-<시각>-chunkNNN-attemptN`으로 이름을 바꿔 보존합니다. 이렇게 하면 재시도 횟수에 세지 않습니다.
  - `blocked.json`은 `blocked-cleared-<시각>.json`으로 옮깁니다.
  - 다음 `parallel`이 같은 묶음을 새 시도로 보냅니다.
  - 모델이 잘못 답해서 거절된 경우에는 쓰지 않습니다.

P3(이예승) 2026-10-28 복구 순서. 실험 폴더에서 실행합니다.

```sh
git fetch origin && git merge --ff-only origin/exp/S15P31E109-193-context-rules-pilot     # 수정 코드 받기
mv runs/ai100-rest-v3/P3/STOP runs/ai100-rest-v3/P3/STOP-invalid-argument-20261028.json
python ai100_rest_v3.py selfcheck --person P3                 # "longest_path_in_real_run"이 259 이하인지 확인
python ai100_rest_v3.py unblock --person P3 --clip fd0e75427a54 --reason "MAX_PATH temp-file bug in ai100_rest_v3 (code fault), agy replies were SUCCESS"
python ai100_rest_v3.py unblock --person P3 --clip 1a148d30f09a --reason "MAX_PATH temp-file bug in ai100_rest_v3 (code fault), agy replies were SUCCESS"
# ff2ad209bea5 chunk 0: attempt1 = 경로 문제(우리 코드), attempt2 = agy INVALID_ARGUMENT(원인 미확인).
# 사용자가 재시도를 정하기 전까지는 보류합니다(다른 클립은 계속 진행):
python ai100_rest_v3.py unblock --person P3 --clip ff2ad209bea5 --park-unresolved --hold --reason "attempt1 MAX_PATH code fault; attempt2 agy INVALID_ARGUMENT 400 held for user decision"
python ai100_rest_v3.py parallel --person P3 --workers 2
```

- 사용자가 ff2ad209bea5 재시도를 승인하면, 그때 `runs/ai100-rest-v3/P3/clips/ff2ad209bea5…/blocked.json`을 `blocked-cleared-<날짜>.json`으로 이름만 바꾸고 `parallel`을 다시 실행합니다.
- 배정표 v3를 아직 적용하지 않았다면, `parallel` 전에 부록 C의 `apply-assignment`를 먼저 합니다.

### 헤드리스 호출 원문

스크립트가 묶음마다 아래 명령으로 **새 agy 프로세스(새 대화)**를 띄우고, 한 번 주고받은 뒤 닫습니다.

```
agy --input-format stream-json --output-format stream-json --disable-slash-commands --sandbox --model gemini-3.8-flash-medium
```

- `--print`는 쓰지 않습니다. 다음 인자를 프롬프트로 먹어 버립니다.
- `--dangerously-skip-permissions`도 쓰지 않습니다. `--sandbox`로 터미널을 제한합니다.
- stdin에 `{"event":"user","message":{"content":"<프롬프트>"}}` 한 줄을 넣습니다.
- stdout은 `init`(conversation_id) → `step_update` … → `result`(status, response, usage, duration_seconds) 순서로 나옵니다.
- 판독 근거는 `~/.gemini/antigravity-cli/brain/<conversation_id>/.system_generated/logs/transcript_full.jsonl`에서 읽습니다.

### 묶음 입력 input.json

`runs/ai100-rest-v3/<P>/clips/<클립 OID>/chunks/<NNN>/input.json`에 들어가는 내용입니다.

| 키 | 내용 |
|---|---|
| `core_samples` | 이번에 라벨할 표본 번호 32개(초 단위, 1fps) |
| `jobs` | 겹침 2장 + 핵심 32장의 이미지 절대 경로와 SHA-256 |
| `previous_overlap`, `previous_handoff`, `previous_max_occurrence` | 같은 클립 앞 묶음의 마지막 2장 라벨, 인계 요약, 마지막 occurrence_id |
| `rules` | `rules.md` v4 전문 |
| `video_ledger` | 같은 클립의 누적 장부(아래) |
| `required_output_schema` | 돌려받을 JSON 형식 |

### 누적 장부 `video_ledger`

- 묶음을 보내기 직전에, 같은 클립에서 이미 검증된 앞 묶음들의 핵심 표본으로 다시 계산합니다. 이 계산에는 모델 호출이 없습니다. 원본 함수는 `ai100_compare.py`의 `ledger_from`입니다.
- 장부에 들어가는 것:
  - `label_counts`: 지금까지 쓴 라벨(phase) 이름별 등장 횟수·표본 수
  - `ongoing`: 진행 중인 단계(stage)·동작(phase)과 각각의 시작 초
  - `alternating_pairs`: 최근 60초 안에서 A,B,A,B…로 번갈아 나오는 동작 쌍. 매번 새 occurrence_id를 받았는지도 함께 적습니다.
- 프롬프트에는 "같은 동작은 장부의 기존 이름을 그대로 쓰고, 새 이름은 정말 새 동작일 때만"이라는 한 줄이 들어갑니다. 이름에만 해당하고, occurrence_id 규칙은 그대로입니다.
- 묶음마다 `ledger-before.json`(보낸 장부)과 `ledger-after.json`(이번 묶음까지 반영)이 저장됩니다.

### 받아들이는 조건

아래를 모두 통과해야 `validated.json`이 생깁니다.

1. `result.status`가 SUCCESS
2. 도구는 `read_file`만 썼고, 읽은 파일은 input.json과 지정 이미지뿐
3. 지정 이미지를 순서대로 한 번 이상 모두 읽음
4. 최종 응답 JSON이 형식 검사(`continuation_runner.validate`)를 통과

통과하면 `method.json`에 `v3-ledger`가 기록됩니다.

### 정지 규칙

| 상황 | 동작 |
|---|---|
| 할당량 문구(`quota`, `limit`, `RESOURCE_EXHAUSTED`, 429) | 모든 세션 정지(`STOP`), **재전송 없음** |
| `INVALID_ARGUMENT` 또는 400 | 그 묶음만 거절(`rejected/…`, 원문은 `agy-error.txt`·`agy-result.json`)하고 1회 재시도, 다른 세션은 계속. 같은 묶음이 두 번이면 그 클립에 `blocked.json` |
| 서로 다른 묶음에서 400이 2번 (`invalid-argument-log.json`에 사람별 누적, 재시작해도 이어짐) | 모든 세션 정지, 재전송 없음 |
| 분류되지 않는 오류, 시간 초과, 프로세스 종료 | 모든 세션 정지, 재전송 없음(판정 못 하면 통과시키지 않음) |
| 셸·터미널 호출, input.json·이미지 밖 파일 열기 | 모든 세션 정지, 재전송 없음 |
| 예산 사전 검사에서 한도 초과 | 보내지 않고 모든 세션 정지 |
| 형식 오류·이미지 덜 읽음 | 그 묶음만 `rejected/chunkNNN-attemptN`으로 옮기고 1회 재시도. 두 번 실패하면 그 클립에 `blocked.json`을 남기고 다음 클립으로 |

- 결과를 모르는(`unknown`) 요청, 즉 `send-intent.json`은 있는데 `turn-end.json`이 없는 묶음은 **다시 보내지 않습니다.** 스크립트도 그런 폴더가 있으면 멈춥니다(assert). 사람이 transcript를 확인한 뒤 처리합니다.

## 5. 라벨링 규칙 요약

원문은 `EXP/rules.md`(v4)입니다.

- 보이는 동작(motion phase)마다 라벨을 붙입니다. 반복되는 동작은 **한 번 한 번 따로** 적습니다. 같은 재료·같은 위치라는 이유로 합치지 않습니다. 레시피 단계로 합치는 일은 S3/S4가 나중에 합니다.
- 동작·재료·출발지·도착지·도구 조작·반복이 바뀌면 새 occurrence_id를 씁니다. 다른 동작 뒤에 같은 동작이 다시 나와도 새 ID입니다.
- 판단할 수 없으면 `visibility=uncertain`, `phase=uncertain`으로 둡니다. 손이 쉬면 `phase=idle`이고, 이 두 경우 ID는 null입니다.
- 1fps 이미지 사이에 보이지 않은 동작을 만들어 넣지 않습니다. 한 장짜리 동작도 남깁니다.
- 겹침 2장은 앞 묶음의 라벨을 유지합니다. 바꿀 때만 `overlap_disagreements`에 근거를 적습니다.

## 6. 결과를 Git에 저장

- 사람별 브랜치를 씁니다: `exp/S15P31E109-193-ai100-relabel-P2`(P3는 `-P3`).
- 커밋하는 것은 **자기 폴더 `EXP/runs/ai100-rest-v3/P2/`뿐**입니다. 다른 사람 폴더와 코드는 커밋하지 않습니다.
- 프레임 jpg(`frames/`)는 다시 만들 수 있으므로 `EXP/.gitignore`에서 제외합니다. 그래도 커밋 전에 `git status`로 jpg가 섞이지 않았는지 확인합니다.
- 커밋 제목은 한국어로 씁니다. 예: `[S15P31E109-193] AI100 재라벨 P2 결과 1차 공유 (12/24클립)`. 이 저장소에 `tools/title_policy/check.py`가 있으면 그것으로 제목을 검사합니다.
- 자기 브랜치로만 push합니다. **master merge는 금지**이고, MR이 필요하면 조율 세션과 정합니다.

```sh
git add experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/runs/ai100-rest-v3/P2
git status --short | grep -i '\.jpg' && echo "jpg가 섞임 - 커밋하지 말 것"
git commit -m "[S15P31E109-193] AI100 재라벨 P2 결과 1차 공유"
git push -u origin exp/S15P31E109-193-ai100-relabel-P2
```

## 7. axMap 선점과 하지 말 것

- 파일을 만들거나 고치기 전에 자기 폴더를 선점합니다. 저장소 루트에서 Jira 키를 붙입니다.
  - MCP: `ax_claim(paths=["experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot/runs/ai100-rest-v3/P2"], task="S15P31E109-193", intent="AI100 재라벨 P2")`
  - TTL은 45분이므로 길게 돌릴 때는 `ax_renew`로 연장하고, 끝나면 반납합니다.
- 하지 말 것:
  - `reviewed` 플래그 변경 금지(어떤 파일이든)
  - 다른 사람 폴더(`P1`, 상대방의 `P2`/`P3`) 쓰기 금지
  - 원본 영상·기존 라벨(`data/ai_training_100_20261021/`, `video/`, `Dataset/`) 수정 금지
  - `--dangerously-skip-permissions`, 자동 재전송, 직접 API 호출 금지
  - 예산 한도를 조율 없이 올리지 않기

## 8. 검수는 별도 단계

이 결과는 전부 AI 초안입니다(`human_reviewed: false`). `reviewed: true`는 사람이 영상을 직접 보고 구간마다 체크하는 **별도 단계**입니다(LabelingStudio). AI 판독이 검증을 통과했다고 해서 검수된 것이 아닙니다. 이 데이터를 학습·평가에 쓰는 것은 `docs/handoffs/20261026_S15P31E109-198_coordination_v2/ai100_input_policy.json`의 사용자 승인 범위 안에서만 허용됩니다.

## 9. 막히면

- 정지(`STOP`) 이유, `rejections.json`, `blocked.json`을 조율 세션에 알립니다.
- 같은 묶음을 손으로 다시 보내지 않습니다.
- 확인하지 못한 항목: agy 설치·로그인 절차, 다른 PC에서 `--sandbox` 동작, 다른 계정의 할당량 크기.

## 부록 — 클립 OID 전체와 LFS 명령

### 부록 A. P2 (모진성) — 원본 22 · 클립 24 · 표본 20,519

| # | 원본 OID | 클립 OID | 길이(초) | 묶음 | 분할 | 이전 상태 |
|---:|---|---|---:|---:|---|---|
| 1 | `57cdbfbf6967785cb6986571cfa39eef41baf04b6fed38a7d4b16faa750807d1` | `f857a250bac92c6cf32f9b34a63d6df411dbe7341b60304987cc79d836a0191e` | 120.0 | 4 | train | complete_deviation |
| 1 | `57cdbfbf6967785cb6986571cfa39eef41baf04b6fed38a7d4b16faa750807d1` | `4173b74a6c028332e9eb29ca24de6ea82107ae3b55da158b5af0c96ce7c6d8af` | 110.5 | 4 | train | unstarted |
| 2 | `eb86f4d259d6116b13e3e7913ff163886554d61a4fe94e8d3c4739ebe306f095` | `2e269ac78d762a18a63d681615a74e5a1d77dcae3c3115b8f7fcd55a560f2c3d` | 426.8 | 14 | train | partial |
| 3 | `d874b0718b24887221a138832563f06234f9097ada06a1f1882b523a0c458de2` | `bc45c111ec1ce4944294b4fc081f37a3e5b0667c07c945c8afbd29560444d8fa` | 457.5 | 15 | train | partial |
| 4 | `cb21318896432bd87d706a08e2e1335bb84dbea4533f16042d878cb8cf90233b` | `4382a1ab9d576ae74c1195542c94ab98b4df8cc79e86c57647372f9e40361ac2` | 907.76 | 29 | train | unstarted_resume_noresult |
| 5 | `c95d3b70af5600a47211e88a958450f46ce10275920dbd3f11abac7cc721729d` | `4fcdab5c5774b12aaf4729742d976dbde3257d8b3036cf279124c198c69f3452` | 934.6 | 30 | train | unstarted |
| 6 | `9ebce6f2889839fcb2e0b85aea74aa0d3dcd9402d350631306614ac382f79d99` | `28fc50c99abf87f6086064d2c782aff000906126897b6019fcb4648f40c82dde` | 1003.6 | 32 | train | unstarted |
| 7 | `70f6f035f765a215f6f78255e340ce7292a1f367e068dfcabe9ca537082adca1` | `e4bfb13a0974599cad71750d7a4479925eb5b060d95580392d3613798a930e20` | 1041.5 | 33 | train | unstarted |
| 8 | `811388f0a931916374917e9a8b4f21688d555a4d5434c479c2d2e5e104eb734d` | `d4fdd2125c99cd3fd2f5189279fdc50e6245460567ff8fab40fe8afe089aca8f` | 1085.32 | 34 | train | unstarted |
| 9 | `edbdbf8c1533a58182f819b04a8a3a07c7c67bc56befbd14b3e3e5ac3ea5ca79` | `890ae45b3a48e5ef63a56ab0af7bf2ad0f9db743b079dc47d2ebd0719f15d957` | 464.0 | 15 | train | unstarted |
| 9 | `edbdbf8c1533a58182f819b04a8a3a07c7c67bc56befbd14b3e3e5ac3ea5ca79` | `6eab907d3cf8c5740d2bbba164b5f311f0927682b0f8f073c86800775acf6015` | 686.96 | 22 | train | unstarted |
| 10 | `d7dbab3ef9421319d9bc64797506cacc1ceed48b148680d1d52eaea0e4fb73de` | `450dc48cdc68ee9a168737c7f5237b886f2005b7f555652fb672d77da769ed06` | 1255.52 | 40 | train | unstarted |
| 11 | `0603fede872b782f3a82c0acdc63945626847181d347fe9cbd16b58bfde53129` | `006008fdb9925ef4e2f6ac2778a26acebf5cfed29bcb7abef963470459b0cdcc` | 1302.8 | 41 | train | unstarted |
| 12 | `d663f8fc8c737f806f84c7716b671e6718d181d2ff57d73e01edde5cfb42a473` | `efc40e868936418d6670c8e4dbf704b4946330312d849463a65444ebe3c8d23b` | 1320.3 | 42 | train | unstarted |
| 13 | `23b4334dbbe4662ae14358bf43610d8d399cb89e8c9d84552c1491af9467e9d4` | `adf37c358d6d23d68c8b25b746884aa796f59a1a5795f9c50e58cdd2894b4998` | 1387.32 | 44 | train | unstarted |
| 14 | `4017a68b4f7730d57f623fd69013d63c23b6e99b17a3d2029558470a3651c1b8` | `76cc42ae7a3f64b23a6eab643298c9f1c497d064fa3c077deb239c9362346762` | 1485.12 | 47 | train | unstarted |
| 15 | `9dd50c4bb2631d6e9edc5a063c04eb317246f5da1d5e4f136093d01b2256f0e8` | `ff77083e2d4619d19814aaaf47e869146c4a81452ae1d5d227348edb51db5400` | 1530.6 | 48 | train | unstarted |
| 16 | `4fc82e02bb6e6c990c025d5402c3c046a8b224c9155bd00bc1594414405fc156` | `67d7db01e96ba94f6fbbda12925add8dd4548b80549aa7eb3e27608db1b4a780` | 1680.0 | 53 | train | unstarted |
| 17 | `1a92bf4ba99c8fbdbab2e29d8efe87e7a2743b74e8ae1fc2b2e25a71e546fcb5` | `adbb07621c0c771a815232740b4c9b7dd0142a83309ba489d121dc4f8abbaf10` | 1866.3 | 59 | train | unstarted |
| 18 | `d39bb3a7bfe1be09401f145878493a9ca245778d8b7e8d04102a4b4722aaf753` | `f1bbbe57664678ec373073bc8146f770aeabf876c4d8d306a07127c57a2ae6f5` | 148.0 | 5 | validation | unstarted |
| 19 | `db7ad9c7178941cc21e1b8a81758b342dadc52cefb4d1a0f6bfd86429494b5a0` | `4c5aca44d54457739bff8ce7fb0a6ac90ac3df04c06b5221b6f6e64b1886c9f7` | 214.5 | 7 | validation | unstarted |
| 20 | `11333248e8acd9b735a3cbb2c92ba9da4809742ef39b24a2b8e9672fdcffa166` | `499881c091ea3e53203dae54fe130a9f97af76d93ae1a7b654f6084de88880b9` | 293.6 | 10 | validation | unstarted |
| 21 | `a25e8f3742bdc86ba9fde2ac6c86f39a8c773b42b9c288696bb7fb09d74af69a` | `bd206fc64a039271ed1dd4aeea1ad1dfe45a55ac242225771553b299ed6f1943` | 331.1 | 11 | validation | unstarted |
| 22 | `f7a4683963814a1c6d86df6ae63f17ecb81779a7cd5c0717348665ae5cda5754` | `23607d57547572bae3e72f723bb0292cca602a8afdc3b65a51329772bee1532f` | 455.3 | 15 | validation | unstarted |

저장소 루트에서 실행(클립 하나씩):

```sh
git lfs pull --include="data/ai_training_100_20261021/clips/f857a250bac92c6cf32f9b34a63d6df411dbe7341b60304987cc79d836a0191e/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/4173b74a6c028332e9eb29ca24de6ea82107ae3b55da158b5af0c96ce7c6d8af/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/2e269ac78d762a18a63d681615a74e5a1d77dcae3c3115b8f7fcd55a560f2c3d/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/bc45c111ec1ce4944294b4fc081f37a3e5b0667c07c945c8afbd29560444d8fa/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/4382a1ab9d576ae74c1195542c94ab98b4df8cc79e86c57647372f9e40361ac2/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/4fcdab5c5774b12aaf4729742d976dbde3257d8b3036cf279124c198c69f3452/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/28fc50c99abf87f6086064d2c782aff000906126897b6019fcb4648f40c82dde/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/e4bfb13a0974599cad71750d7a4479925eb5b060d95580392d3613798a930e20/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/d4fdd2125c99cd3fd2f5189279fdc50e6245460567ff8fab40fe8afe089aca8f/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/890ae45b3a48e5ef63a56ab0af7bf2ad0f9db743b079dc47d2ebd0719f15d957/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/6eab907d3cf8c5740d2bbba164b5f311f0927682b0f8f073c86800775acf6015/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/450dc48cdc68ee9a168737c7f5237b886f2005b7f555652fb672d77da769ed06/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/006008fdb9925ef4e2f6ac2778a26acebf5cfed29bcb7abef963470459b0cdcc/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/efc40e868936418d6670c8e4dbf704b4946330312d849463a65444ebe3c8d23b/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/adf37c358d6d23d68c8b25b746884aa796f59a1a5795f9c50e58cdd2894b4998/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/76cc42ae7a3f64b23a6eab643298c9f1c497d064fa3c077deb239c9362346762/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/ff77083e2d4619d19814aaaf47e869146c4a81452ae1d5d227348edb51db5400/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/67d7db01e96ba94f6fbbda12925add8dd4548b80549aa7eb3e27608db1b4a780/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/adbb07621c0c771a815232740b4c9b7dd0142a83309ba489d121dc4f8abbaf10/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/f1bbbe57664678ec373073bc8146f770aeabf876c4d8d306a07127c57a2ae6f5/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/4c5aca44d54457739bff8ce7fb0a6ac90ac3df04c06b5221b6f6e64b1886c9f7/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/499881c091ea3e53203dae54fe130a9f97af76d93ae1a7b654f6084de88880b9/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/bd206fc64a039271ed1dd4aeea1ad1dfe45a55ac242225771553b299ed6f1943/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/23607d57547572bae3e72f723bb0292cca602a8afdc3b65a51329772bee1532f/video.mp4" --exclude=""
```

### 부록 B. P3 (이예승) — 원본 23 · 클립 23 · 표본 20,459

| # | 원본 OID | 클립 OID | 길이(초) | 묶음 | 분할 | 이전 상태 |
|---:|---|---|---:|---:|---|---|
| 1 | `bc4c8356b7124dfcf6654e5f156b8931402393f813fa20fe7e27f638149ad10b` | `fd0e75427a54d8969098ea025963cb6d7c501caa5fa538fea1a7f378c37e2efd` | 8.0 | 1 | train | complete_deviation |
| 2 | `a1066c9c2614234f3fd5f09956b02dafb51731a8651fde7e5d0244f9c040fb73` | `1a148d30f09a63f6f2673c5f8457eecdfb3f6f1a972ca7c63b0c79dd8af55b1e` | 16.5 | 1 | train | complete_deviation |
| 3 | `04d154561f043d25bce9e0402030653cd2d26b93f610bae9c6724d455b1a1aaa` | `ff2ad209bea58e423c65ec604504087e0d03a7983ec1a8b26b7a6f5bc2498389` | 772.0 | 25 | train | unstarted_resume_noresult |
| 4 | `f4f91d19a522d7db218181afe0e86c0d47610e0a5197787e496924caf43645f9` | `b8c54a94d2d1533e3565b5ddf495e33bfacb392c11bc4f8952ef61bddcbd91af` | 812.2 | 26 | train | unstarted_resume_noresult |
| 5 | `7289c4e8474a9cb1effaefac7d3368c412a728662e500779e69090c5f8a8a137` | `fa12b9c66a3df49e709b4c484d292b54fc4d0ff52161929563850eb3d35cc737` | 912.76 | 29 | train | unstarted |
| 6 | `2a8bc6ba6c4824a9b59fa12086d3c2f8a34176701bf5a856e89840fe730beb68` | `f9297b035b359b0a81cfb932476dc7d39624cf91e35e7baec25b17cddced7840` | 982.6 | 31 | train | unstarted |
| 7 | `33bae1fdb884636970a44dd6875a1c1cda408864740c2dd9d4d7c330881a081e` | `9d4d2372b63358575c73e2c8da22bb5dfcdcde826e952d61ca69e443bc133c08` | 1030.5 | 33 | train | unstarted |
| 8 | `a75d6a3933e93d57208e28e77e3f261d1b759f60dfdb447683b6751658ad3d9f` | `0dc9ed9bb3b0d9f9260b6146d4d793bd7478f3d80341847d4c3906022e1ec174` | 1084.0 | 34 | train | unstarted |
| 9 | `825a5f39e058f331dea8268d134e2285d5bc0f7460283ea86c982716695f2d4a` | `bfb2511bda674c4ca77a585a7205d1dd9212fc9997d9f2023ba750a55484f6db` | 1222.3 | 39 | train | unstarted |
| 10 | `8c97d6190d6fa8b0ad135b0e0f7d2aa0c6762413a299fbc5ab87bb803cfaedb5` | `4afbec1d9b4d1c204ec2ec7214094ee6c1c20314be5a801ceef585467d6eb64c` | 1283.0 | 41 | train | unstarted |
| 11 | `ef4c9ab774e8e6d70bf969000b7fad7d328e6780183e94505a489130832a6dc6` | `58f1dc67930db371acd775005ccdcae570bd3b9d85fafbe17bf6de855acdeeb1` | 1313.3 | 42 | train | unstarted |
| 12 | `1cd8ffedc0c5c9582cf4f4b9a21398e59005b9c432fbeaa4a051005e44472f50` | `06a751861e57cd8246605d54584b04a4a8fea45d425d8da66ee52255c8e10766` | 1335.72 | 42 | train | unstarted |
| 13 | `a54dabe5ee7d49a751c685c1bf262b67a330f3d4d08457eba6c37048241f7074` | `ea9c6bd2fccad640fa28b2f28c2e2c0827a82685806b174ef4e399d82c1cc556` | 1395.32 | 44 | train | unstarted |
| 14 | `1426d8f426db83ae00b990b65032c29ce0241c3b9fe31b20bd23590f23a1184b` | `886cc7d97a57051c85e00e6bd8a0c1b188aa825d33442584ed8c7fbca525c491` | 1406.52 | 44 | train | unstarted |
| 15 | `9a9b7db415c198f136bcf6210d7e503a7a213b734ee60e4f6adba2e89f525e51` | `852dbee6bf653934725dc09cf41ba4cb7649f1d144e8040f1d8a5d34d46e0126` | 1600.2 | 51 | train | unstarted |
| 16 | `c1a1c399802aa3a9432c125c508211209d99418a5c409870b3da01f16649e1be` | `e8819d3c419bc6dc6e401a4d753d1179ccd0e907e4d9c69cc72f86d31959ea29` | 1694.5 | 53 | train | unstarted |
| 17 | `81547b0d6ebe56f55ed5888e8956c8884447e5c65a763a67c9245efa2b6075c8` | `efb5ba0baa83859942f43cf02cf2476da8af631d5d7f895ca2f09b91ec6995a7` | 1798.8 | 57 | train | unstarted |
| 18 | `953a5a53fedc52e26dafc976c3d4659f9e298d08571d8d2c3be53f8289ea53ee` | `3958c6b18a9e3e1f45a94bb5ac0a01508d86f8fd21d19c8d7785d054287bf8fe` | 161.2 | 6 | validation | unstarted |
| 19 | `1e8b88543b2cbcaf2a738f0f5dd6ce91c35ea1a88527f3321124d61e1ae7f437` | `e0a49e600c6409aaf799bba88ab38e49b844591dbb9b43c332a4fe76f823a9b6` | 228.8 | 8 | validation | unstarted |
| 20 | `11afde5903b481854fbd40ff7ded21f8931bfcb8a8aac99d68ce1e33405713da` | `b9d5d8244a041139de6358d7ace6da29bf64696190138b6fcfb260fc6f84eb81` | 233.7 | 8 | validation | unstarted |
| 21 | `1d4226d8c265522bfac2ecb5bd1dce74c51d5b9a16326fda35d16b27dec6ec5f` | `af9cbb99610673a5043648bc2e847f6f9af48e9de815d835b037e4820627056c` | 314.8 | 10 | validation | unstarted |
| 22 | `4980823ff7a2999ffc45b8eb57fad25770c5c1ac18117f51b0cd37d4f3bedebc` | `e1b899698a79aae7b42542415a3dc8e6af91e4330d330a6c35dd949a69f404d5` | 411.8 | 13 | validation | unstarted |
| 23 | `17ae1d406d28bb87fec90ce8ab186c69f2139518bead4a00d512dd1d856b1454` | `88010e6b27de5d5fbacd230dd66e70794049d9758c8720e09c22f1c258400e31` | 432.0 | 14 | validation | unstarted |

저장소 루트에서 실행(클립 하나씩):

```sh
git lfs pull --include="data/ai_training_100_20261021/clips/fd0e75427a54d8969098ea025963cb6d7c501caa5fa538fea1a7f378c37e2efd/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/1a148d30f09a63f6f2673c5f8457eecdfb3f6f1a972ca7c63b0c79dd8af55b1e/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/ff2ad209bea58e423c65ec604504087e0d03a7983ec1a8b26b7a6f5bc2498389/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/b8c54a94d2d1533e3565b5ddf495e33bfacb392c11bc4f8952ef61bddcbd91af/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/fa12b9c66a3df49e709b4c484d292b54fc4d0ff52161929563850eb3d35cc737/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/f9297b035b359b0a81cfb932476dc7d39624cf91e35e7baec25b17cddced7840/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/9d4d2372b63358575c73e2c8da22bb5dfcdcde826e952d61ca69e443bc133c08/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/0dc9ed9bb3b0d9f9260b6146d4d793bd7478f3d80341847d4c3906022e1ec174/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/bfb2511bda674c4ca77a585a7205d1dd9212fc9997d9f2023ba750a55484f6db/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/4afbec1d9b4d1c204ec2ec7214094ee6c1c20314be5a801ceef585467d6eb64c/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/58f1dc67930db371acd775005ccdcae570bd3b9d85fafbe17bf6de855acdeeb1/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/06a751861e57cd8246605d54584b04a4a8fea45d425d8da66ee52255c8e10766/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/ea9c6bd2fccad640fa28b2f28c2e2c0827a82685806b174ef4e399d82c1cc556/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/886cc7d97a57051c85e00e6bd8a0c1b188aa825d33442584ed8c7fbca525c491/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/852dbee6bf653934725dc09cf41ba4cb7649f1d144e8040f1d8a5d34d46e0126/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/e8819d3c419bc6dc6e401a4d753d1179ccd0e907e4d9c69cc72f86d31959ea29/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/efb5ba0baa83859942f43cf02cf2476da8af631d5d7f895ca2f09b91ec6995a7/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/3958c6b18a9e3e1f45a94bb5ac0a01508d86f8fd21d19c8d7785d054287bf8fe/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/e0a49e600c6409aaf799bba88ab38e49b844591dbb9b43c332a4fe76f823a9b6/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/b9d5d8244a041139de6358d7ace6da29bf64696190138b6fcfb260fc6f84eb81/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/af9cbb99610673a5043648bc2e847f6f9af48e9de815d835b037e4820627056c/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/e1b899698a79aae7b42542415a3dc8e6af91e4330d330a6c35dd949a69f404d5/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/88010e6b27de5d5fbacd230dd66e70794049d9758c8720e09c22f1c258400e31/video.mp4" --exclude=""
```

## 부록 C — 배정표 v3 추가분 (P1 할당량 소진, 2026-10-28)

> 조율 세션이 알려 준 경우에만 적용합니다. 배정표 v2는 그대로 두고, v3(`runs/ai100-rest-v3/assignment-v3.json`)에 이유를 기록했습니다.
> P1에서 손대지 않은 원본 14개만 넘어옵니다. 반쯤 진행된 클립은 P1에 남습니다(실행 폴더가 사람마다 달라서 이어받을 수 없음).

적용 순서(자기 폴더에서 실행 중이면 먼저 멈춤):

```sh
cd experiments/boundary_detection/20261027_S15P31E109-193_context_rules_pilot
echo "{\"reason\": \"switch to assignment v3\"}" > runs/ai100-rest-v3/P2/STOP     # 처리 중 묶음은 끝까지 받고 멈춤
python ai100_rest_v3.py progress --person P2                                         # stop_file true, worker가 모두 stopped인지 확인
mv runs/ai100-rest-v3/P2/STOP runs/ai100-rest-v3/P2/STOP-switch-assignment-v3.json
python ai100_rest_v3.py apply-assignment --person P2 --assignment runs/ai100-rest-v3/assignment-v3.json --dry-run   # added_clips·missing_media 확인
# missing_media가 0이 아니면 출력된 git lfs pull 명령을 저장소 루트에서 실행
python ai100_rest_v3.py apply-assignment --person P2 --assignment runs/ai100-rest-v3/assignment-v3.json
python ai100_rest_v3.py parallel --person P2 --workers 2      # 한도를 바꿀 때만 --budget-tokens N
```

- 이전 selection.json은 `selection-before-assignment-v3-<시각>.json`으로, 바꾼 기록은 `assignment-switch-<시각>.json`으로 남습니다.
- 이미 검증된 묶음은 그대로 건너뜁니다. 새 클립은 원래 목록 뒤에 붙어 마지막에 처리됩니다.

### P2 (모진성) 추가 — 원본 7 · 표본 7,132 · 묶음 226 (합계 원본 29 · 표본 27,651)

| 원본 OID | 클립 OID | 길이(초) | 묶음 | 분할 |
|---|---|---:|---:|---|
| `620e03913d405a21900aef833c8514c6119a45fda16c352060cde8558647e5cf` | `77e854eeacb8e69b9df033d3ff3e5f520b72e46ff4b9a2046aaa0e9a7918ce37` | 2109.7 | 66 | train |
| `5ee232396d651af1322ad2d18758c0f62d57eaf2d24d49aae03bc26b234e1f4d` | `a6001d79e8f2a2c2ec90a0a0bb33e7f8f6fd4a505c2ffbfc3aaa29122cc01422` | 1407.0 | 44 | train |
| `dc786930a1e7cb36e8ae3b2c97875b0b33a00658c0705e5d3d6a159b83dc67c7` | `46a6afc31f7f503343cb3f94bdef2e32c8569934847bc81a9e70318f258e2e8f` | 1320.7 | 42 | train |
| `2dc20967a57a72a03bb6a5b0c7b54b92506405873c933dbf6a8b0b648c33d48a` | `1df230cf4b0504e096950545c9c5ab67dbcc454ed2f5e6fbfa2a7570643da503` | 1227.0 | 39 | train |
| `033290c7d976d4d0f1b7e0eb3010bb567722a28be808a309016594922a4407ed` | `bcf4b4eacff32573bf96b7d2ed3b80d68c50cc2e42767038788616c072f12c16` | 426.68 | 14 | validation |
| `d6734bc144cef7b5c5dc9df93a88af7102a728a4dc0efdff8890380165b0dd05` | `e07aa0d1137d3ecd6e127c0d41ab1ce97efe99c039c6d3ac9edb7f0398b84ae3` | 396.0 | 13 | validation |
| `2d6b9079376b52a0598ae0d834c41eace4b77b3a2dceae5dc7356a33cea5a7a2` | `773b2d392be0faea336c22f7a83a21abea42424d4e1c6cfaf286a30a41d28110` | 244.0 | 8 | validation |

```sh
git lfs pull --include="data/ai_training_100_20261021/clips/77e854eeacb8e69b9df033d3ff3e5f520b72e46ff4b9a2046aaa0e9a7918ce37/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/a6001d79e8f2a2c2ec90a0a0bb33e7f8f6fd4a505c2ffbfc3aaa29122cc01422/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/46a6afc31f7f503343cb3f94bdef2e32c8569934847bc81a9e70318f258e2e8f/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/1df230cf4b0504e096950545c9c5ab67dbcc454ed2f5e6fbfa2a7570643da503/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/bcf4b4eacff32573bf96b7d2ed3b80d68c50cc2e42767038788616c072f12c16/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/e07aa0d1137d3ecd6e127c0d41ab1ce97efe99c039c6d3ac9edb7f0398b84ae3/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/773b2d392be0faea336c22f7a83a21abea42424d4e1c6cfaf286a30a41d28110/video.mp4" --exclude=""
```

### P3 (이예승) 추가 — 원본 7 · 표본 7,286 · 묶음 231 (합계 원본 30 · 표본 27,745)

| 원본 OID | 클립 OID | 길이(초) | 묶음 | 분할 |
|---|---|---:|---:|---|
| `805f40bddf1942b67865e92e09fb81c3ae696083bda95354e44b789895c9bd8b` | `f796ed2b004cee22a7e753de60a87e8f922a401ed5381b4eed056945f35fa853` | 1619.2 | 51 | validation |
| `391c419cbe032ac6a4fa0af82b3f7eeffb1decff47fb47e1830d0d121cde2cda` | `6baf959345da4b22cac21021265e1b664b8d7e1806ba406b516fc8751f671487` | 1506.7 | 48 | validation |
| `1225a0709cc63e109a8d3795654bc7405645cf3100712cf734922def179322c3` | `9dd87cb3d9a256abc233dd5bbced867fd63f128bc4fa37da2d0082ff88b17246` | 1364.52 | 43 | validation |
| `40cf74790f600a98f8a321ca3113f371ec191c9530335429d3a64c62a3e5a92d` | `c063bdd517410aceb1fbbcd52a396d10ad3cdae6d16659281779b93f0feb36b8` | 1292.92 | 41 | train |
| `8091a1c947fb74c09bfae489454a88b960913b5ada7e37c7b5c1bc6dffe7ced4` | `1146c535f9be25339b15c81c01fd6f41055c96ebe6b980199d0d0fd2e5453be8` | 1111.5 | 35 | train |
| `faac9b5a60b51fddec8d59e332c879aa409770fd64ceb58c24b3ac2e97c976bf` | `1f5c45c1ffd892d3f86fef77de5e1e6d83bc9368b86caa05e6ca5b61a8f696ef` | 222.0 | 7 | validation |
| `089c5cd9f1c1a35c3bf08aadbeda4e19023cb019f5ac3b930f78d711bbc3b08e` | `3ce9bf3cac1d39d10db1a73be2fc63718ffec6155b141a219003c5bce73f2e46` | 167.0 | 6 | validation |

```sh
git lfs pull --include="data/ai_training_100_20261021/clips/f796ed2b004cee22a7e753de60a87e8f922a401ed5381b4eed056945f35fa853/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/6baf959345da4b22cac21021265e1b664b8d7e1806ba406b516fc8751f671487/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/9dd87cb3d9a256abc233dd5bbced867fd63f128bc4fa37da2d0082ff88b17246/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/c063bdd517410aceb1fbbcd52a396d10ad3cdae6d16659281779b93f0feb36b8/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/1146c535f9be25339b15c81c01fd6f41055c96ebe6b980199d0d0fd2e5453be8/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/1f5c45c1ffd892d3f86fef77de5e1e6d83bc9368b86caa05e6ca5b61a8f696ef/video.mp4" --exclude=""
git lfs pull --include="data/ai_training_100_20261021/clips/3ce9bf3cac1d39d10db1a73be2fc63718ffec6155b141a219003c5bce73f2e46/video.mp4" --exclude=""
```
