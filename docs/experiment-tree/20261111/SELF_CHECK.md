# 대화 기억 없이 이어 갈 수 있는지 확인한 결과

2026-11-11 오전에 실제로 해 본 결과다. 장부를 세운 세션이 실행했고, 첫 줄만 대화 기억이 없는 새 에이전트가 실행했다. "된다"는 이날 이 PC에서 실제로 성공했다는 뜻이고, 3일 내내 된다는 보장은 아니다.

**요약:** 장부 읽기, Jira 조회·댓글·상태 변경, glab MR 생성·병합, axMap 선점·반납은 모두 됐다. 안 된 것은 하나다. `glab mr create`를 그대로 쓰면 병합할 때 장부 브랜치가 지워진다. 우회 명령은 아래에 있고 시험을 통과했다. 대화 비우기(`clear_session`)와 감시 예약은 확인하지 못했다.

| 확인 항목 | 결과 | 어떻게 해 봤나 | 막힌 것과 우회 |
|---|---|---|---|
| 장부와 `git log`만으로 지금 상태와 다음 할 일이 나오는가 | 됨, 결함을 고친 뒤 재시험은 안 함 | 대화 기억이 없는 새 에이전트에게 `drafts/tree_pointer.md` 경로만 주고 읽혔다. 돌고 있는 작업 없음, `1-가`·`1-나` 판정 대기, 다음 할 일, 사용자에게 물을 것을 맞게 답했다 | 그 시험에서 결함이 나왔다. 판정이 아직 안 잰 심판 값에 기대는 순서 모순, 심판 정의의 빈칸, 낡은 비용 값, 자기 역할을 아는 법 없음. MR !469에서 고쳤다 |
| 비운 직후 첫 행동 순서 | 됨 | 같은 에이전트가 `AGENTS.md`, 안내 파일, 장부, `git fetch`·`git log`, Jira를 순서대로 실행했다 | 없음 |
| Jira 인증 | 됨 | `atlassianUserInfo`가 장효준 계정을 돌려줌. 새 에이전트의 조회도 성공 | 도구가 지연 로딩이라 먼저 `ToolSearch`로 `mcp__atlassian__*`을 불러야 한다. 인증 만료 시각은 미확인. 실패하면 `rules/jira-axmap.md`대로 할 일을 파일에 적어 두고 사용자에게 알린다 |
| Jira 조회 | 됨 | `getJiraIssue`, `searchJiraIssuesUsingJql` | 검색 결과가 크면 파일로 저장되니 `fields`를 좁힌다 |
| Jira 생성·연결 | 됨 | S15P31E109-563, -564 생성, Relates 연결 5개, 재조회로 Parent·담당자·포인트 확인 | 유형 이름은 `작업`, 포인트는 `customfield_10031` |
| Jira 댓글 | 됨 | S15P31E109-563에 댓글(ID 322289) | 없음 |
| Jira 상태 변경 | 됨 | `transitionJiraIssue`로 두 Task를 진행 중(전이 ID 21)으로 옮기고 재조회. 완료는 31 | 없음 |
| glab 인증 | 됨 | `GITLAB_TOKEN`을 비우고 `auth status`와 `personal_access_tokens/self` 확인. 토큰 이름 일치, 만료 2026-11-28 | 3일 기간 안에는 만료되지 않는다 |
| glab MR 생성 | 됨 | MR !468, !469 생성. 원격 제목 한국어, 종료 명령 없음 확인 | 없음 |
| glab MR 병합 | 됨, 기본값으로는 브랜치가 지워짐 | !468을 `glab mr merge --yes`로 병합. 병합 뒤 Jira 563은 진행 중 그대로 | `glab mr create`는 `force_remove_source_branch=true`로 만들어 원격 브랜치가 지워졌다. 아래 명령으로 만든 !469는 병합 뒤 브랜치가 남았다 |
| 지워진 브랜치 복구 | 됨 | 로컬 브랜치에서 일반 `git push`로 다시 만들었다. 강제 push 불필요 | 없음 |
| axMap 선점 | 됨 | `ax_claim`(`cwd`에 `S15P31E109` 절대 경로)으로 `docs/experiment-tree/20261111` 선점 | 기본 만료 45분이다. 길어지면 다시 선점한다. `ax_renew`는 시험하지 않았다 |
| axMap 겹침 거부 | 됨 | 다른 세션 ID(`AXMAP_SESSION`)로 같은 경로를 CLI 선점하니 거부됨 | 같은 사용자 이름의 세션끼리도 막으므로 장부 잠금으로 쓸 수 있다. 쓰고 나면 바로 반납한다 |
| axMap 반납 | 됨 | 시험 세션으로 임시 경로를 선점·반납하고 목록에서 사라진 것을 확인 | 없음 |
| Runpod 조회 | 됨 | `list-pods`가 포드 0개를 돌려줌 | 포드 생성은 시험하지 않았다(비용 발생) |
| 세션 이름 변경 | 됨 | `set_session_title` | 없음 |
| 대화 비우기 `clear_session` | 미실행 | 시험하면 이 세션의 작업 맥락이 사라져 실행하지 않았다 | 승인 창에서 막힐 수 있다. 막히면 `rules/context-compact.md`대로 상태를 적고 새 세션에 넘긴다 |
| 감시 예약 | 안 보임 | `list_scheduled_tasks` 0건 | 세션 안 예약이나 클라우드 예약은 이 조회에 안 나온다. 조율 세션이 확인한다 |
| 새 worktree 생성 | 됨, 느림 | LFS skip 확인 뒤 `git worktree add`. 280초를 넘겨 백그라운드로 넘어갔다 | 저장소가 커서 오래 걸린다. 처음부터 백그라운드로 돌린다 |

## 매일 병합 명령

작업 폴더는 장부 worktree다. `GITLAB_TOKEN`을 비우고 실행한다. glab은 `C:/Users/SSAFY/AppData/Local/Programs/glab/glab.exe`에 있다. 본문에 종료 명령을 쓰지 않는다.

```bash
git fetch origin master && git merge -m "S15P31E109-563: master 변경을 장부 브랜치에 맞춤" origin/master
git push origin docs/S15P31E109-563-experiment-tree
glab api -X POST "projects/s15-final%2FS15P31E109/merge_requests" -f source_branch=docs/S15P31E109-563-experiment-tree -f target_branch=master -f "title=S15P31E109-563: <한국어로 쓴 변경 내용>" -f "description=<한국어 본문>" -f remove_source_branch=false
glab mr merge <위 응답의 iid> --yes
git ls-remote origin refs/heads/docs/S15P31E109-563-experiment-tree
```

병합에 `-m`을 빼면 Git의 영어 기본 메시지가 제목 검사에서 걸려 "Not committing merge"로 멈추고 병합 중 상태가 남는다(11/11 실제로 멈춤). 그렇게 멈추면 `git merge --abort`로 되돌린다. 제목은 올리기 전에 `python tools/title_policy/check.py --kind mr --title "<제목>"`으로 검사한다. 마지막 명령이 빈 결과면 브랜치가 지워진 것이니 일반 `git push`로 다시 만든다.

## 다른 PC 이어받기 시험

2026-11-11 12:30 무렵 이 PC에서 실제로 해 본 결과다. 다른 PC에서 돌린 것은 아니고, 임시 폴더에 장부 브랜치만 얕게 받아(`GIT_LFS_SKIP_SMUDGE=1`, `--depth 5`) 다른 PC를 흉내 냈다. 시험한 쪽은 `claude -p`로 새로 띄운 Opus medium이다. 사용자 설정, 자동 메모리, MCP 도구를 끄고(`--setting-sources project --strict-mcp-config`) `START_HERE.md`부터 읽게 했다. 폴더 밖과 외부 서비스는 보지 말라고 지시만 했으므로, 문서만으로 답했다는 것은 그 지시를 지켰다는 전제다.

| 확인 항목 | 결과 | 어떻게 해 봤나 | 막힌 것과 우회 |
|---|---|---|---|
| 새로 받기 | 안 됨 → 고침 | 첫 시도는 "Filename too long"으로 체크아웃 실패(`docs/`도 안 생김) | `git -c core.longpaths=true clone`으로 성공. `START_HERE.md` 2절에 넣었다 |
| 지금 돌고 있는 것 | 됨 | 포드 0개, 실행 중 `1-다-0`·`5`·`0-이어받기`, 끝난 `1-심`·`1-가`·`1-나`를 장부 시점과 함께 답함 | 포드·Jira의 실시간 상태는 도구를 꺼서 안 봄 |
| 다음 할 일 | 됨 | 이어받기 7단계와 실험 다음 일을 순서대로 답함 | 없음 |
| 이 PC 없이 못 하는 일 | 됨 | 세션·백그라운드, 미push 커밋과 로컬 자료, 라벨링 DB, 서버 배포 키, 비밀번호·Gemini 키, 메신저, 키 옮기기 전의 Runpod, glab을 답함 | 없음 |
| 실행 중 마디를 실제로 이어 가기 | 미확인 | `1-다-0`·`5`의 이어받기 칸이 아직 비어 있다 | 맡은 세션이 채운다. 비어 있을 때 대처를 `START_HERE.md` 7절에 넣었다 |
| 도구 설치·로그인, 파이썬 환경 | 미확인 | 다른 PC가 없어 명령을 실행하지 못했다 | 처음 받을 때 실행해 보고 틀리면 고친다 |

시험에서 나와 고친 것: 절 번호 오류, 세션 도구 안내 없음, glab 없을 때 안내, 실험 브랜치에서 근거 파일 받는 법, 칸이 비었을 때 대처, Runpod 한도 100/150달러와 볼륨 120/150GB 불일치. 고친 뒤 재시험은 하지 않았다.

조율 세션 몫으로 남긴 지적: `1-심-2`는 마디가 아직 없고 "고정 심판은 실험이 고칠 수 없다"는 원칙과 부딪친다. `1-다-0`이 쓰는 AI200·AI300에 `reviewed: true` 규칙의 예외가 적혀 있지 않다. `tree.json`에 마디 `4`, `4-0`이 없고 조율 상태도 낡았다. `1-다`는 `대기`인데 자식 `1-다-0`은 `실행 중`이다.
