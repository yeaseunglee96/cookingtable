# 검증·테스트 기록

Jira: [S15P31E109-171](https://ssafy.atlassian.net/browse/S15P31E109-171) (기록 작성 [S15P31E109-175](https://ssafy.atlassian.net/browse/S15P31E109-175)) · 작성: 2026-10-23 · 본문: [README.md](README.md)

v3 계열 실험 4개 공유와 모진성 PC 체크아웃 정리·갱신에서 실제로 수행한 확인과 결과다. 모두 에이전트 실행이며 사람 검토는 없다.

## 1. 공유 전 점검 (4개 폴더)

| 확인 | 결과 |
|---|---|
| 커밋 대상 파일 수 | toward90 2,005 · v3_global 2,717(+README 1) · five_stage 1,171 · temporal_window 1,516. 복사 전후·스테이징 수 일치(총 7,412개, 문서·인덱스 포함) |
| 비밀값 패턴 | 3건 검출, 모두 `.env`에서 `GEMINI_API_KEY=` 줄을 찾는 코드(toward90 `run.py` 132행, five_stage 416행, temporal_window 139행). 실제 키 0건 |
| 경로 길이 | 260자 초과 0개 |
| LFS | five_stage의 jpg 172개가 LFS 대상, push 시 객체 171개(12MB) 업로드(내용이 같은 파일 1쌍) |
| 인덱스 행 | 사용자 stash의 3행을 원문 그대로, v3_global 1행 추가. diff 4줄 추가뿐. 의존 관계는 원격에 있는 `20261019_S15P31E109-89_five_stage_pilot`에서 시작 |
| v3 README 수치 | 토큰/분을 결과 파일로 다시 계산(holdout 45.767분, dev 102.247분)해 근사값 3개를 실제 값으로 수정 |

## 2. 저장소 검증 (원격 master 기준 worktree)

| 확인 | 결과 |
|---|---|
| `tools/dataset/validate_experiments.py` | 통과(index 70행, 계열 6, 별칭 414) |
| `test_experiment_layout.py` / `test_recorded_paths.cjs` | 5건 OK / 3건 통과 |
| GitLab 장애 | 2026-10-23 09:5x 전후 HTTP 500·502로 axMap 장부·fetch 실패. 반쪽 잠금을 피하려 선점·push를 보류하고 로컬 커밋만 만든 뒤, 1분 간격 확인으로 10:02:46 복구를 확인하고 선점·push |
| MR [!88](https://lab.ssafy.com/s15-final/S15P31E109/-/merge_requests/88) | 대상 master, 충돌 없음, `Closes S15P31E109-171` 한 줄 확인. 사용자가 웹에서 병합(병합 커밋 `6ec1c6365`, 11:00:45) |
| Jira | 병합 1초 뒤 연동이 완료로 전이. 담당·포인트 유지 확인 후 결과란 보완 |
| 작업 worktree 정리 | 작업 트리 깨끗함과 원격 master 포함을 확인한 뒤 worktree·로컬 브랜치 삭제 |

## 3. 체크아웃 정리 (2026-10-22 ~ 23)

| 확인 | 결과 |
|---|---|
| -139 로컬 사본 삭제 전 | 146개 파일이 원격 master와 바이트 단위 동일(다름 0, 없음 0) |
| index.csv 충돌 원인 | `REBASE_HEAD`는 있으나 `rebase-merge`·`rebase-apply` 없음, 충돌 표시가 stash 형식, `stash@{0}` 내용은 index.csv 4행뿐 → pull 후 autostash 재적용 충돌로 판단 |
| 해제 | 충돌 파일·stash 패치 백업 후 HEAD로 복원, `index.csv == HEAD` 확인 |
| 다른 작업 보호 | index.csv를 다른 에이전트(S15P31E109-141)가 선점 중일 때는 손대지 않음. 루트의 `merge_audit.py`·`resolve_all_conflicts.py`, `video/*.before-merge` 5개는 다른 세션 파일이라 유지 |
| 명령 실수 | 2026-10-23 GitLab 장애 중 fetch 실패 뒤 `;`로 이어진 `git checkout <브랜치>`가 사용자 체크아웃에서 실행됨(브랜치가 없어 실패). 직후 브랜치 master, HEAD `6ec1c6365`, sparse 설정 없음, 추적 변경 없음을 확인. 이후 명령은 `set -e`로 묶음 |

## 4. 체크아웃 최신화 (2026-10-23)

| 확인 | 결과 |
|---|---|
| pull 전 충돌 대상 | 미추적 파일 중 원격과 경로가 겹치는 것은 4개 폴더의 7,409개뿐. 일반 파일 7,237개는 바이트 동일, LFS jpg 172개는 SHA-256이 포인터 oid와 일치(불일치 0) |
| 설정 | `core.longpaths=true`(원격에 260자 초과 경로 20개) |
| 실행 | 겹치는 폴더를 저장소 밖 백업으로 옮긴 뒤 `git pull --ff-only`. 11:10:19~11:32:45, 종료 코드 0 |
| 결과 | HEAD `a9e17a73f` → `6ec1c6365`, 추적 변경 없음, LFS 미다운로드 0개, 정리 문서·v3 README 로컬 존재 |
| 복원 | 백업에만 있던 무시 대상 파일 34개(로그·`__pycache__` 등)를 제자리로 복사, 백업 파일 중 체크아웃에 없는 것 0개 |
| stash | 4행이 master의 index.csv에 원문 그대로 있음을 확인한 뒤 `stash@{0}` 삭제(남은 stash 0) |
| 임시 설정 | `.git/info/exclude`의 -139 캐시 줄 삭제, 폴더 `.gitignore`가 캐시를 무시함을 `git check-ignore`로 확인 |

## 5. 확인하지 못한 것

- 누가 2026-10-22 pull을 실행했는지(기록 없음).
- 백업 폴더 `C:\Users\SSAFY\S15P31E109_pull_backup_20261023`는 확인 후에도 남겨 두었으며 삭제는 사용자 판단.
