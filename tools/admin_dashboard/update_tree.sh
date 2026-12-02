#!/usr/bin/env bash
# 실험 나무 화면 갱신을 한 번에 한다(S15P31E109-771): 장부 → tree_data.js → 새 브랜치·MR → GitLab 병합 → 운영 배포.
# 장부(TREE.md)에 가지·마디가 새로 생기거나 상태·판정이 바뀔 때마다 조율 세션이 돌린다. 갱신마다 새 MR 하나다.
#
#   K15_KEY=<서버 키 파일 경로> bash tools/admin_dashboard/update_tree.sh S15P31E109-<번호> "<무엇이 바뀌었나 한 문장>"
#     예) ... update_tree.sh S15P31E109-563 "마디 4-25를 닫고 판정을 넣음"
#   셋째 인자: --no-deploy 면 병합까지만(K15_KEY가 없어도 병합까지만), --dry-run 이면 장부와 master 자료를 비교만 하고 멈춘다.
#
# 작업 폴더를 바꾸지 않는다: 새 파일을 임시 폴더에서 만들고, 임시 색인으로 origin/master 위에 커밋 하나를 만들어 push한다
# (checkout·worktree 없음, LFS 내용 받지 않음). 그래서 어느 worktree에서 돌려도 그 폴더의 변경을 건드리지 않는다.
# glab은 이 PC의 keyring 로그인을 쓴다. GITLAB_TOKEN은 비운다(rules/glab-token.md). glab auth login 금지.
set -euo pipefail
KEY="${1:?첫 인자에 Jira 키를 주세요(예: S15P31E109-563)}"
WHAT="${2:?둘째 인자에 무엇이 바뀌었는지 한 문장을 주세요}"
MODE="${3:-}"
REPO_PATH="s15-final/S15P31E109"
GLAB="${GLAB:-/c/Users/SSAFY/AppData/Local/Programs/glab/glab.exe}"
command -v "$GLAB" >/dev/null 2>&1 || GLAB=glab
unset GITLAB_TOKEN
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
g() { git -c "filter.lfs.process=git-lfs filter-process --skip" "$@"; }  # LFS 내용은 받지 않는다
STAMP="$(date +%Y%m%d-%H%M)"
NUM="${KEY#S15P31E109-}"
BRANCH="docs/S15P31E109-${NUM}-tree-refresh-${STAMP}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "1/5 장부·master 받기"
g fetch -q origin master docs/S15P31E109-563-experiment-tree
BASE="$(git rev-parse origin/master)"

echo "2/5 master의 build_tree.py로 tree_data.js 다시 만들기"
git show "$BASE:tools/admin_dashboard/build_tree.py" > "$TMP/build_tree.py"
TREE_REPO="$ROOT" python "$TMP/build_tree.py" --out "$TMP/tree_data.js"
if git show "$BASE:tools/admin_dashboard/tree_data.js" | python -c "
import sys,json,re
old=sys.stdin.buffer.read().decode('utf-8'); new=open(sys.argv[1],encoding='utf-8').read()  # Windows 기본 cp949로 읽지 않게 바이트로 받는다
strip=lambda s: re.sub(r'\"generated_at\": \"[^\"]*\", ', '', s.replace('\r', ''))  # 만든 시각과 줄바꿈 문자(CRLF)는 비교에서 뺀다
sys.exit(0 if strip(old)==strip(new) else 1)" "$TMP/tree_data.js"; then
  echo "장부가 master의 화면 자료와 같습니다. 새 MR을 만들지 않습니다."; exit 0
fi

if [ "$MODE" = "--dry-run" ]; then echo "장부가 master의 화면 자료와 다릅니다. --dry-run이라 여기서 멈춥니다(MR 안 만듦)."; exit 0; fi
echo "3/5 origin/master 위에 커밋 하나 만들어 새 브랜치로 push(MR 만들기)"
TITLE="${KEY}: 실험 나무 화면 자료를 장부 최신으로 갱신함(${WHAT})"
python tools/title_policy/check.py --kind commit --title "$TITLE"
python tools/title_policy/check.py --kind mr --title "$TITLE"
SRC="$(python -c "import re,sys;t=open(sys.argv[1],encoding='utf-8').read();print(re.search(r'\"source\": \"([^\"]*)\"',t).group(1))" "$TMP/tree_data.js")"
COUNTS="$(python -c "
import json,sys,collections
t=open(sys.argv[1],encoding='utf-8').read(); d=json.loads(t[t.index('{'):t.rindex('}')+1])
c=collections.Counter(n['kind'] for n in d['nodes']); L={'running':'실행 중','judging':'판정 대기','pass':'통과','partial':'부분 통과','fail':'기각·취소','wait':'대기·보류'}
print(f\"마디 {len(d['nodes'])}개: \"+', '.join(f'{L.get(k,k)} {v}' for k,v in c.items()))" "$TMP/tree_data.js")"
export GIT_INDEX_FILE="$TMP/index"
git read-tree "$BASE"
BLOB="$(git hash-object -w --path tools/admin_dashboard/tree_data.js "$TMP/tree_data.js")"  # --path: 저장소 줄바꿈 규칙(LF)으로 저장
git update-index --cacheinfo "100644,$BLOB,tools/admin_dashboard/tree_data.js"
TREE="$(git write-tree)"
unset GIT_INDEX_FILE
MSG="$TITLE

장부 ${SRC}를 build_tree.py로 다시 읽어 tools/admin_dashboard/tree_data.js만 바꿨다.
${COUNTS}.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
COMMIT="$(git commit-tree "$TREE" -p "$BASE" -m "$MSG")"
BODY="## 무엇을 왜
관리자 대시보드의 「실험 나무」 화면(https://k15e109.p.ssafy.io/admin/#/tree)이 장부(TREE.md)의 지금 상태를 보이게 자료를 다시 만들었습니다. 바뀐 점: ${WHAT}.

## 바뀐 것
- \`tools/admin_dashboard/tree_data.js\` 한 파일. \`build_tree.py\`(master 판)가 장부 ${SRC}를 읽어 만들었습니다.
- ${COUNTS}.

## 확인한 것
- 장부와 master의 화면 자료가 달라서 이 MR을 만들었습니다(같으면 MR을 만들지 않음).
- 병합 뒤 \`deploy.sh\`로 운영에 올리고, 운영 화면의 「자료 기준」 줄이 위 장부 커밋인지 봅니다.

## 한계
- 판정은 사람 검수가 아니라 조율 세션이 실행 전에 정한 기준으로 장부에 적은 것입니다.
- 이 MR은 \`tools/admin_dashboard/update_tree.sh\`가 만들었습니다(갱신 절차: 대시보드 README 「실험 나무 화면 갱신 절차」).

Relates ${KEY}

🤖 Generated with [Claude Code](https://claude.com/claude-code)"
g push -o merge_request.create -o merge_request.target=master -o merge_request.remove_source_branch \
  -o "merge_request.title=$TITLE" origin "$COMMIT:refs/heads/$BRANCH"
IID=""
for i in 1 2 3 4 5 6; do
  IID="$("$GLAB" api "projects/s15-final%2FS15P31E109/merge_requests?source_branch=$BRANCH&state=opened" | python -c "import json,sys;a=json.load(sys.stdin);print(a[0]['iid'] if a else '')")"
  [ -n "$IID" ] && break; sleep 5
done
[ -n "$IID" ] || { echo "MR을 찾지 못했습니다. 브랜치 $BRANCH 를 GitLab에서 확인하세요."; exit 1; }
"$GLAB" mr update "$IID" --repo "$REPO_PATH" --description "$BODY" >/dev/null
echo "MR !$IID 만듦: https://lab.ssafy.com/$REPO_PATH/-/merge_requests/$IID"

echo "4/5 GitLab에서 병합"
for i in 1 2 3 4 5 6 7 8 9 10; do
  if "$GLAB" mr merge "$IID" --repo "$REPO_PATH" --yes --remove-source-branch; then break; fi
  [ "$i" = 10 ] && { echo "병합하지 못했습니다. MR !$IID 를 확인하세요."; exit 1; }
  sleep 10
done
STATE="$("$GLAB" api "projects/s15-final%2FS15P31E109/merge_requests/$IID" | python -c "import json,sys;print(json.load(sys.stdin)['state'])")"
echo "MR !$IID 상태: $STATE"
[ "$STATE" = merged ] || exit 1

if [ "$MODE" = "--no-deploy" ] || [ -z "${K15_KEY:-}" ]; then
  echo "5/5 배포 건너뜀(--no-deploy 또는 K15_KEY 없음). 배포: K15_KEY=<키> bash tools/admin_dashboard/deploy.sh (master 판에서)"; exit 0
fi
echo "5/5 병합된 master의 대시보드를 운영에 배포"
g fetch -q origin master
mkdir -p "$TMP/dash"
git archive origin/master tools/admin_dashboard | tar -x -C "$TMP/dash"
bash "$TMP/dash/tools/admin_dashboard/deploy.sh" 2>&1 | grep -v "not a git repository" || true
echo "배포한 master 커밋: $(git rev-parse --short=10 origin/master)"
echo "끝. 운영 https://k15e109.p.ssafy.io/admin/#/tree 의 「자료 기준」이 ${SRC} 인지 확인하세요."
