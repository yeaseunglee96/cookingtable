# 로컬 체크아웃 정리와 v3 계열 재료 투입 실험 공유 기록

작성일: 2026-10-23 · Jira: [S15P31E109-171](https://ssafy.atlassian.net/browse/S15P31E109-171) · 선행: [S15P31E109-139](https://ssafy.atlassian.net/browse/S15P31E109-139) · 작성: 에이전트(모진성 세션)

모진성 PC의 공유 체크아웃(`C:\Users\SSAFY\SSAFY\S15P31E109`)에서 S15P31E109-139 병합 뒤 남은 정리와, 그 분석이 읽는 미공유 실험 4개의 공유 과정을 남긴다. 다른 PC의 체크아웃에는 해당하지 않는다.

## 1. 발견한 상태 (2026-10-22 ~ 23)

| 항목 | 상태 |
|---|---|
| `experiments/index.csv` | `UU`(병합 충돌). 표시가 `Updated upstream` / `Stashed changes` |
| `stash@{0}` | `WIP on master: dc6886a8b` — index.csv에 4행(five_stage, temporal_window, toward90, -139) |
| HEAD | `a9e17a73f`(pull fast-forward), 원격 master는 그 뒤 `34e754356`까지 진행 |
| `REBASE_HEAD` | `22b3292e3`(2026-10-16 "라벨링 작업 완료"), `rebase-merge`/`rebase-apply` 폴더 없음 |

원인: 누군가 로컬 수정이 있는 상태에서 `git pull`을 실행했고, 자동 보관(stash)한 index.csv 수정을 다시 적용하다가 충돌한 채 멈췄다. pull 자체(fast-forward)는 끝나 있었다. `REBASE_HEAD`는 10월 16일 작업이 남긴 오래된 표시이며 이번 충돌과 무관하다. 누가 pull을 실행했는지는 기록이 없어 확인하지 못했다.

## 2. 한 일

1. **-139 로컬 사본 정리**(2026-10-22): MR !83 병합 후, 체크아웃에 미추적으로 남은 `20261022_S15P31E109-139_segmentation_toward90/`의 파일 146개가 원격 master와 바이트 단위로 같음을 확인하고 지웠다(pull 시 덮어쓰기 오류 방지). 무시 대상인 `cache/`(약 1.5GB)·`runs/*/scores.npz`·로그는 남겼다. 폴더 `.gitignore`가 pull로 돌아오기 전까지 캐시가 커밋되지 않도록 `.git/info/exclude`에 `/experiments/boundary_detection/20261022_S15P31E109-139_segmentation_toward90/cache/` 한 줄을 추가했다.
2. **index.csv 충돌 해제**(2026-10-23): 충돌 파일과 stash 패치를 백업한 뒤 `git checkout HEAD -- experiments/index.csv`로 HEAD 버전에 맞췄다. 사용자 3행은 `stash@{0}`에 그대로 두었고, 이 Task로 원격에 정식 등록한다.
3. **pull은 하지 않음**: 받아야 할 파일 7,103개(LFS 2,117개) 중 20개가 260자 경로를 넘고, 체크아웃의 `core.longpaths`가 꺼져 있어 중간 실패로 반쯤 갱신될 위험이 있었다.
4. **v3 계열 실험 4개 공유**: 별도 worktree(`C:\Users\SSAFY\wt171`, `core.longpaths=true`, LFS 내용 미다운로드)에서 원격 master 위에 커밋했다. 사용자 체크아웃의 브랜치·파일은 바꾸지 않았다.

| 폴더 | 파일 | 비고 |
|---|---|---|
| `20261021_five_stage_gemini_routing` | 1,171 | LFS jpg 172개 |
| `20261021_temporal_window_routing` | 1,516 | |
| `20261021_adding_event_toward90` | 2,005 | 평가 v2·Gemini 호출 함수(다른 실험이 import) |
| `20261021_adding_event_v3_global` | 2,717 + README | holdout 동결 실행 결과 포함, README 신규 |

점검: 비밀값 패턴 검색에서 걸린 3건은 `.env`에서 `GEMINI_API_KEY=` 줄을 찾는 코드였고 실제 키는 없었다. 260자 초과 경로 0개. `index.csv`에는 stash의 사용자 3행을 원문 그대로 옮기고 v3_global 1행을 추가했다.

## 3. 사용자가 할 일

1. **최신 master 받기**(선택, LFS 대용량 다운로드 발생):
   ```powershell
   git config core.longpaths true
   git pull --ff-only
   ```
2. pull 뒤 정리:
   - `git stash list`의 `stash@{0}`은 4행이 모두 master에 들어갔으므로 `git stash drop stash@{0}`으로 지워도 된다.
   - `.git/info/exclude`의 -139 캐시 줄은 폴더 `.gitignore`가 돌아오면 지워도 된다.
   - 체크아웃의 4개 실험 폴더 미추적 사본은 pull 시 같은 경로 파일과 충돌할 수 있다. 내용은 이번 커밋과 같으므로, pull 전에 폴더를 다른 곳으로 옮기거나 지운 뒤 pull한다(무시 대상 캐시·로그는 필요하면 다시 옮겨 놓는다).
3. 손대지 않은 파일: 루트의 `merge_audit.py`, `resolve_all_conflicts.py`와 `video/` 아래 `*.audit.jsonl.before-merge` 5개는 다른 세션이 만든 미추적 파일이라 그대로 두었다. `REBASE_HEAD` 표시도 남아 있다.

## 4. 연결

- 분석·보고서: [S15P31E109-139 REPORT](../../../experiments/boundary_detection/20261022_S15P31E109-139_segmentation_toward90/REPORT.md)
- v3 결과: [adding_event_v3_global README](../../../experiments/boundary_detection/20261021_adding_event_v3_global/README.md)
- 운영 규칙: [팀 컨벤션](../../team-convention.md), [Jira 연동](../../jira-merge-integration.md)
