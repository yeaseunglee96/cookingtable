# 여기서 시작: 다른 컴퓨터에서 실험 나무 이어받기

이 파일 하나만 읽고 다른 컴퓨터에서 새 **조율 세션**(실험 전체를 판단하고 일을 나눠 맡기는 Claude 세션)을 시작할 수 있게 쓴 문서다. 사용자 장효준은 09~18시에는 회사 PC, 그 밖의 시간에는 다른 PC를 켠다. 3일 자율 실험(2026-11-11~13)이 PC를 바꿔도 끊기지 않게 하는 것이 목적이다.

실험의 목표는 "회사에 줄 초 단위 (동작, 재료) 라벨을 맞게 만드는 것"이다. 진행 상태는 같은 폴더의 `TREE.md`(실험 나무 장부, 질문을 가지로 나눠 시험한 기록)에 있다. 이 파일은 **어떻게 이어받는가**만 적고, **지금 어디까지 왔는가**는 장부를 본다.

## 1. 넘어오는 것과 넘어오지 않는 것

| 넘어온다 | 넘어오지 않는다(이전 PC에만 있음) |
|---|---|
| 팀 저장소(Git): 장부, push된 실험 브랜치 | 세션 대화와 세션 ID(`local_…`). 장부 표의 ID로는 말을 걸 수 없다 |
| Jira: 가지별 Task S15P31E109-563(0 장부 운영), -564(1 재료 이름), -644(2), -642(3), -643(4), -645(5 영상 수집). 대응표 `JIRA_MAP.md` | 세션 안 예약. 6절을 보고 다시 건다 |
| Runpod 볼륨 `f1fzlowvs2`와 돌고 있는 포드 | 돌던 백그라운드 명령. PC를 끄면 끊긴다 |
| axMap 선점 기록(저장소의 `axmap` 장부 브랜치로 공유) | `drafts/`, `local-data/`, `shared-data/`, 자동 메모리, push 안 한 커밋 |

작업 폴더의 규칙(`AGENTS.md`, `rules/`)은 Git 밖이라 사본을 이 폴더 `workspace-rules/`에 두었다. 다른 PC에 원본이 없으면 사본을 따른다.

## 2. 저장소 받기

Git Bash에서 실행한다. **LFS(영상처럼 큰 파일을 따로 받는 Git 기능) 자동 내려받기를 꺼야 한다.** 켜 두면 영상 전체를 받는다. 작업 폴더 이름은 PC마다 달라도 되며, 아래에서는 `<작업폴더>`라고 쓴다.

이미 저장소가 있으면 먼저 확인한다. 결과가 `git-lfs filter-process --skip`이 아니면 세 번째 줄의 설정부터 건다.

```bash
git -C <작업폴더>/S15P31E109 config --local filter.lfs.process
```

저장소가 없으면 새로 받는다.

```bash
cd <작업폴더>
GIT_LFS_SKIP_SMUDGE=1 git -c core.longpaths=true clone https://lab.ssafy.com/s15-final/S15P31E109.git S15P31E109
git -C S15P31E109 config --local core.longpaths true
git -C S15P31E109 lfs install --local --skip-smudge
```

`core.longpaths`를 빼면 Windows에서 "Filename too long"으로 체크아웃이 실패한다. 저장소에 경로가 아주 긴 파일이 있기 때문이다(11/11 새로 받기 시험에서 실제로 실패). 이미 있는 저장소에도 이 설정을 건다.

LFS 파일 내용이 필요하면 `git lfs pull`을 하기 전에 **사용자에게 경로·개수·크기를 말하고 물은 뒤** `--include`로 좁혀서 받는다(`workspace-rules/rules/git-lfs.md`).

## 3. 장부 worktree 만들기

장부는 브랜치 `docs/S15P31E109-563-experiment-tree`에 쌓이고 하루 한 번 master에 병합된다. 최신 장부를 보려면 master가 아니라 이 브랜치를 쓴다. 저장소가 커서 몇 분 걸리므로 백그라운드로 돌린다.

```bash
cd <작업폴더>/S15P31E109
git fetch origin
git worktree add ../S15P31E109-tree -B docs/S15P31E109-563-experiment-tree origin/docs/S15P31E109-563-experiment-tree
```

장부를 커밋할 때는 `git add docs/experiment-tree/20261111`처럼 경로를 좁힌다. 마디의 근거 파일(`PREREG.md` 등)은 그 마디에 적힌 실험 브랜치에 있으므로 `git fetch origin <브랜치>`로 받아 본다.

장부 파일: `docs/experiment-tree/20261111/`의 `TREE.md`(원본), `tree.json`(기계용 사본), `SELF_CHECK.md`(도구 확인표, 매일 병합 명령), `START_HERE.md`(이 파일).

## 4. 도구와 인증

키·토큰 값은 파일·채팅·로그에 쓰지 않는다. 로그인은 사용자가 직접 해야 하는 것이 많다. 안 되는 항목은 조율 상태의 "사용자에게 물을 것"에 적고, 나머지 일을 계속한다.

| 도구 | 왜 필요한가 | 준비 | 확인 |
|---|---|---|---|
| Claude 앱·`claude` CLI | 세션 실행, Opus 호출(`claude -p`, 구독 로그인) | 사용자가 로그인 | `claude --version` |
| 세션 도구 | 새 세션 시작(`mcp__ccd_session__start_session`), 목록(`mcp__ccd_session_mgmt__list_sessions`), 대화 크기(`get_usage`), 비우기(`clear_session`) | Claude 데스크톱 앱의 Code 탭에 들어 있다. CLI만으로는 없으므로 조율 세션은 앱에서 연다 | 도구 목록에 보이는지 본다 |
| Jira | 가지의 진행 기록 | `claude mcp add --transport http -s user atlassian https://mcp.atlassian.com/v1/mcp` 뒤 사용자가 브라우저로 인증. cloudId `15a21def-11f5-4358-ab48-074194685963`, 유형 `작업`, 포인트 `customfield_10031`, 전이 21=진행 중·31=완료 | `getJiraIssue`로 S15P31E109-563 조회 |
| Git push | 장부·결과 올리기 | 사용자의 lab.ssafy.com 자격 증명 | `git ls-remote origin HEAD` |
| glab | MR 생성·병합 | 토큰 이름 `claude-codex-glab-S15P31E109`(권한 `api`, 만료 2026-11-28)은 회사 PC 키링에 있다. **에이전트는 `glab auth login`을 하지 않는다.** glab이 없거나 로그인이 없으면 사용자에게 알린다. 설치와 로그인(그 PC용 토큰을 쓸지 포함)은 사용자가 한다. 실행 전에 `GITLAB_TOKEN`을 비운다 | `glab auth status --hostname lab.ssafy.com` |
| axMap | 팀 파일을 고치기 전에 선점 | Node 20 이상에서 `npm install -g axmap-cli@latest` 뒤 `axmap setup`. 명령마다 `--cwd S15P31E109` | `axmap status --cwd S15P31E109` |
| Runpod 키 | 포드·볼륨 사용 | 회사 PC 바탕화면의 `runpod-keys` 폴더를 USB 등으로 직접 옮기고(Git·메신저 금지), 그 폴더에서 `powershell -ExecutionPolicy Bypass -File .\import-runpod-keys.ps1`을 실행한다. 사용자 환경 변수 `RUNPOD_API_KEY`, `RUNPOD_S3_ACCESS_KEY`, `RUNPOD_S3_SECRET_KEY`가 생긴다 | 변수 이름이 있는지만 본다. 값은 출력하지 않는다 |
| Runpod MCP | 포드 조회·생성 | `workspace-rules/rules/runpod-key.md`와 키 폴더의 `읽어주세요.txt`대로 `@runpod/mcp-server@4.9.1`을 추가하고 앱을 다시 시작 | `list-pods` |
| Runpod 볼륨 S3 | 큰 파일 주고받기 | 볼륨 `f1fzlowvs2`, 엔드포인트 `https://s3api-eu-ro-1.runpod.io/`, 리전 `EU-RO-1`, 크기 150GB(11/11 조회). 포드도 EU-RO-1에 만든다 | boto3로 최상위 폴더 조회 |
| `codex` CLI | Luna(`gpt-6-luna`) 호출 | `npm install -g @openai/codex` 뒤 사용자가 `codex login` | `codex --version` |
| `runpodctl` | 포드 안에서 스스로 멈추기 | 포드 이미지에 있으면 설치 불필요 | 없음 |

Runpod 한도는 3일 합계 150달러, 마디 하나당 최대 20달러다. 규칙 사본 `runpod-key.md`의 "하루 30달러, 과금 전 확인"과 "120GB"는 예전 값이고, 이 3일 동안은 장부의 승인과 위 표가 맞다.

## 5. 파이썬 환경

모든 세션이 공용 가상환경 하나를 쓴다. 회사 PC에서는 `C:/Users/SSAFY/.venvs/robotable-ml`이다. 다른 PC에 없으면 Python 3.12로 만든다. 아래는 회사 PC의 실제 판이다. `peft`는 회사 PC에 없으며, LoRA 학습은 포드에서 그때 설치한다.

```bash
python -m venv ~/.venvs/robotable-ml
~/.venvs/robotable-ml/Scripts/python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
~/.venvs/robotable-ml/Scripts/python -m pip install transformers==5.22.1 sentence-transformers==6.2.0 open-clip-torch==3.3.0 opencv-python==5.0.0.93 pillow==13.0.0 numpy==2.5.4 boto3==1.43.124 imageio-ffmpeg==0.7.0 ruptures==1.1.10 lightgbm==4.7.0
```

ffmpeg는 PATH 대신 `imageio_ffmpeg.get_ffmpeg_exe()`로 얻는다. 이 명령은 다른 PC에서 실제로 돌려 보지 않았다.

## 6. 조율 세션이 다시 걸 것

새 조율 세션과 하위 세션의 모델은 **Opus medium**(`claude-opus-5-5`, effort medium)이다. 세션 안 예약은 세션을 시작한 뒤 다시 걸어야 한다(도구 `CronCreate`). 앱을 끄면 사라진다. 아래 두 전달문에서 `<장부>`는 장부 worktree의 `docs/experiment-tree/20261111`로 바꿔 넣는다.

**매시 정기 점검.** cron `17 * * * *`, 반복.

> 정기 점검(조율 세션, 1시간 주기). 사용자에게 묻지 말고 진행한다. 순서: (1) `<장부>/START_HERE.md`와 `<장부>/TREE.md`를 읽는다. (2) `mcp__ccd_session_mgmt__list_sessions` {"linked": true}로 하위 세션 상태를 보고, 끝난 세션은 결과 파일·커밋을 직접 확인해 장부의 해당 마디에 결과와 판정을 적는다. (3) Runpod 포드 목록을 확인해 장부에 없는 포드나 방치된 포드가 있으면 장부에 적고 처리한다. 비용 누계를 갱신한다(3일 합계 150달러, 마디 하나당 최대 20달러). (4) 가지 규칙에 따라 다음 마디를 정하고, 빈 자리가 있으면 새 하위 세션을 Opus medium(`claude-opus-5-5`, effort medium)으로 시작한다. 한 세션은 마디 하나만 맡고, 전달문에는 작업 폴더 규칙(한국어, 처음 보는 사람 기준 글쓰기, 세션 이름 갱신, LFS skip, glab 토큰, axMap 선점, 제목 검사, `<장부>/workspace-rules/rules/context-compact.md`)과 장부 위치를 적는다. 영상 수집 세션이 멈춰 있으면 이어서 하라고 한 줄 보내고, 이 PC에 그 세션이 없으면 마디 `5`를 새 세션으로 연다. (5) 장부 "조율 상태"를 갱신해 커밋·push한다. (6) `mcp__ccd_session_mgmt__get_usage`로 이 세션의 대화 크기를 확인하고, `<장부>/workspace-rules/rules/context-compact.md` 조건(약 1시간 경과 또는 창의 절반 초과)에 해당하고 사용자가 대화 중이 아니면 `clear_session`(self)을 부른다. 답변은 세 줄 안으로 짧게 쓴다.

회사 PC의 원문과 다른 곳은 세 군데다. 읽는 파일을 `drafts/tree_pointer.md`에서 `START_HERE.md`로, 규칙 경로를 저장소 사본으로, 한도를 100달러에서 지금 값으로 고쳤다.

**PC 넘기기 점검.** 매일 반복. 회사 PC는 cron `50 16 * * *`(18시에 끄기 전). 다른 PC는 사용자가 끄는 시각의 약 1시간 전으로 건다. 끄는 시각을 아직 듣지 못했으면 09시 전을 가정해 `10 8 * * *`로 건다.

> PC 넘기기 점검(사용자가 곧 이 PC를 끄고 다른 PC를 켠다). `<장부>/workspace-rules/rules/context-compact.md`의 "다른 컴퓨터에서 이어받기" 절과 장부의 넘기기 절차를 따른다. (1) 실행 중인 모든 하위 세션에 SendMessage로 "50분 안에 결과와 장부의 이어받기 칸을 커밋·push하고, 큰 파일은 Runpod 볼륨에 올리고, PC에서 도는 백그라운드 작업은 어디까지 끝났는지 적은 뒤 멈춰라"를 보낸다. (2) Runpod 포드 목록을 확인해 켜 둘 포드(밤새 도는 작업)와 끌 포드를 가려 장부에 ID·시간당 가격·끝나는 조건을 적는다. (3) 각 세션의 push를 `git log`로 직접 확인하고, 장부 "조율 상태"에 넘기는 시각, 마디별 상태, 받는 쪽이 먼저 할 일 세 가지를 적어 커밋·push하고 master에 병합한다. (4) 사용자에게 세 줄로 보고한다: push가 확인된 것, 확인 안 된 것, 다른 PC에서 가장 먼저 할 일.

## 7. 이어받은 직후 순서

1. `workspace-rules/AGENTS.md`를 읽는다. 작업 폴더에 원본이 있으면 원본을 읽는다.
2. 장부 worktree에서 `git fetch origin` 뒤 `git status -sb`로 뒤처졌으면 `git pull --rebase`한다. `git log -5 origin/docs/S15P31E109-563-experiment-tree`로 마지막 갱신을 본다.
3. `TREE.md`의 "조율 상태"(넘기는 시각, 받는 쪽이 먼저 할 일)를 읽는다. 전달문에 마디 ID가 있으면 그 마디를 맡은 세션이고, 없으면 조율 세션이다.
4. Runpod `list-pods`로 돌고 있는 포드를 본다. 장부에 적힌 포드와 맞춰 보고, 없는 포드나 끝났는데 살아 있는 포드를 먼저 처리한다.
5. `JIRA_MAP.md`를 읽고 Jira 가지 Task(-563, -564, -644, -642, -643, -645)의 상태와 본문을 본다. 가지별 색인은 `branches/`에 있다.
6. `실행 중`이던 마디마다 "이어받기" 칸을 읽고 **새 세션으로 다시 연다.** 전달문에는 장부 위치, 마디 ID, 이 파일의 7절을 적는다. 이전 PC의 세션은 부르지 않는다. 칸이 비어 있으면(PC가 넘기기 없이 꺼진 경우) 그 마디의 브랜치 `git log`와 볼륨 폴더를 보고, 끝난 것이 확인되지 않은 단계는 처음부터 다시 한다.
7. 조율 상태의 세션 표를 새 세션 ID로 고치고, 6절의 예약 두 개를 건다. 커밋·push한다.

8. **끝난 세션은 바로 지운다(2026-11-12 사용자 지시).** 맡은 일이 끝났고 더 이어 갈 가지가 아닌 세션은 삭제한다. 지우기 전에 그 세션의 브랜치·MR·장부 기록·Jira에 합칠 것이 남았는지 보고, 남았으면 새 세션을 열기 전에 먼저 받아서 합친다. 자세한 규칙은 `TREE.md`의 "가지 규칙"에 있다.

## 8. 이전 PC 없이는 못 하는 일

| 못 하는 일 | 왜 | 대신 할 수 있는 것 |
|---|---|---|
| 이전 PC의 세션에 말을 걸거나 대화를 읽기 | 세션과 대화는 PC 안에만 있다 | 장부로 새 세션을 연다 |
| 이전 PC에서 돌던 백그라운드 명령 이어 가기 | PC를 끄면 끊긴다 | 끝난 항목을 건너뛰게 만든 스크립트를 다시 돌린다. 앞으로는 포드에서 돌린다 |
| push하지 않은 커밋과 `drafts/`의 실험 중간 파일 쓰기 | Git에 없다 | 넘기기 때 push하고 볼륨에 올린다. 빠졌으면 마디의 "이어받기" 칸의 다시 만드는 방법을 쓴다 |
| `shared-data/`(AI100 약 8.9GB·EPIC-KITCHENS 약 1.8GB 프레임), `local-data/`(수집 원본 약 0.8GB, 학습된 어댑터 약 42MB) 바로 쓰기 | PC 안에만 있다 | 볼륨의 `s15p31e109-524-ingr/`, `s15p31e109-559-ai300/`, `s15p31e109-ek*`에 있는 것을 받거나 원본에서 다시 만든다. 같은 파일이 볼륨에 다 있는지는 미확인이므로 마디의 이어받기 칸을 따른다 |
| 사람 라벨링 DB 이어 쓰기 | Docker 볼륨이 PC마다 따로다 | 저장소 `AGENTS.md`의 "Moving human labels between computers"대로 체크포인트를 옮긴다 |
| 팀 서버 배포(`tools/admin_dashboard/deploy.sh`) | 서버 키 `K15E109T.pem`이 필요하다. 회사 PC와 집 PC(`C:/Users/rlead/Downloads/`)의 내려받기 폴더에는 있다(2026-11-12 집 PC에서 접속 확인). 그 밖의 PC에는 없다 | 사용자가 키를 직접 옮기거나, 회사 PC가 켜질 때 한다 |
| 관리자 화면 비밀번호·오류 리포트 키 쓰기, Gemini 호출 | `personal-notes/`, 작업 폴더 `.env`에 있다 | 사용자가 직접 옮긴다. 저장소에 넣지 않는다 |
| SSAFY 내부 메신저 자료 읽기(`ssafy-meeting` 도구) | 회사 PC의 앱에 연결돼 있다 | 사용자에게 묻거나 회사 PC가 켜질 때 한다 |

GPU도 PC마다 다르다. 회사 PC는 RTX 4050이다. 재현성이 중요한 측정은 어느 PC에서 돌렸는지 결과에 적거나 포드에서 돌린다.

## 9. 판단 기준(자동 메모리에만 있던 것)

자동 메모리는 PC를 넘어오지 않으므로, 실험 판단에 영향을 주는 사용자 결정을 옮겨 둔다.

- 승인 범위는 `TREE.md` 머리말과 "사용자 지시"에 있다. 그 안의 push·병합·배포·팀원 메시지는 다시 묻지 않고, 강제 push·DB 삭제·한도 초과 지출은 묻는다.
- 회사가 준 정답 시트는 회사 시험용 라벨이므로 기준으로 삼지 않는다. 기준과 벤치마크는 우리가 세운다.
- S1(영상에서 동작 변화를 찾는 단계)의 정답에 사람 기준 비중을 두지 않는다. 보이는 동작 변화 전부가 정답이고, 단계로 묶기는 S4(뒤 단계)의 일이다.
- 영상에 소리가 없을 수 있어 소리 신호는 쓰지 않는다.
- 내부 약칭은 풀어 쓰고, 시험 결과는 수치가 무엇을 센 값인지 함께 쓴다. 팀원에게 보내는 글은 쉬운 말로 맥락부터 쓴다.
- 검증이 끝난 작업은 Draft로 묵히지 않고 바로 병합한다.
- 필요한 측정은 비어 있는 세션에 바로 맡긴다. 실제 작업은 하위 세션이 하고, 조율 세션은 판단과 요약을 맡는다.
