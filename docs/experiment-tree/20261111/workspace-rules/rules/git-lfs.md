> **사본입니다.** 원본은 작업 폴더의 `rules/git-lfs.md`(이 PC `C:/Users/SSAFY/Desktop/robotable_hj_workspace/rules/git-lfs.md`)이고, 2026-11-11 12:12(한국 시간)에 복사했습니다. 작업 폴더는 Git 저장소가 아니어서 다른 PC에 원본이 없을 수 있어 두었습니다. 원본이 있으면 원본이 맞습니다.

# Git 최신화 때 LFS 파일은 묻고 받는다 — 사용자 지시, 2026-10-30

- `S15P31E109`과 그 worktree들은 `git lfs install --local --skip-smudge`로 LFS 자동 다운로드를 꺼 두었다. pull·브랜치 전환·worktree 생성 때 LFS 파일은 포인터로만 남는다. 이 설정을 되돌리지 않는다(`git lfs install` 재실행 금지).
- Git을 최신화하기(fetch·pull·checkout·worktree 생성) 전에 `git config --local filter.lfs.process`가 `git-lfs filter-process --skip`인지 확인한다. 아니면 먼저 skip 설정을 다시 걸고 진행한다. 새 clone은 `GIT_LFS_SKIP_SMUDGE=1`을 붙여서 한다.
- 최신화 뒤 새로 들어온 LFS 파일이 있으면 경로·개수·전체 크기·올린 사람을 사용자에게 보고한다. `git lfs pull`·`git lfs fetch`·`git lfs checkout`처럼 LFS 내용을 받는 명령은 **사용자에게 먼저 묻고**, 허락받은 경로만 `--include`로 좁혀서 받는다. 경로를 지정하지 않고 전체를 받지 않는다.
- 다른 세션에 Git 작업을 넘길 때 이 규칙을 전달문에 적는다.

