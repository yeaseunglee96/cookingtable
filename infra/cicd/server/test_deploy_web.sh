#!/bin/sh
# Local test for k15e109-deploy-web (no server, no root): sh infra/cicd/server/test_deploy_web.sh  (Linux/WSL, GNU tar)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
export K15E109_WEB_DEST="$T/www/cooking_app" K15E109_WEB_LOG="$T/deploy.log"
mkdir -p "$T/www" "$K15E109_WEB_DEST" && echo old > "$K15E109_WEB_DEST/index.html"
run() { sh "$HERE/k15e109-deploy-web" "$@" 2>/dev/null; }
fail=0
check() { if [ "$1" = "$2" ]; then echo "ok   $3"; else echo "FAIL $3 (exit $1, want $2)"; fail=1; fi; }
bundle() { rm -rf "$T/b" && mkdir -p "$T/b/_expo" && echo "$1" > "$T/b/index.html" && echo js > "$T/b/_expo/a.js"; }
tgz() { tar -C "$T/b" -czf "$T/b.tgz" .; }

bundle new; tgz
run abc1234 < "$T/b.tgz"; check $? 0 "deploys a good bundle"
[ "$(cat "$K15E109_WEB_DEST/index.html")" = new ] && [ "$(cat "$K15E109_WEB_DEST.old/index.html")" = old ]; check $? 0 "live is new, previous kept as .old"

run 'abc; rm -rf /' < "$T/b.tgz"; check $? 2 "refuses a version that is not a hex SHA"
run < "$T/b.tgz"; check $? 2 "refuses no argument"
run abc12 < "$T/b.tgz"; check $? 2 "refuses a too-short SHA"

bundle mapped; echo x > "$T/b/_expo/a.js.map"; tgz
run abc1235 < "$T/b.tgz"; check $? 4 "refuses a bundle with a source map"
bundle linked; ln -s /etc/passwd "$T/b/passwd"; tgz
run abc1236 < "$T/b.tgz"; check $? 4 "refuses a bundle with a symlink"
rm -rf "$T/b" && mkdir -p "$T/b" && echo x > "$T/b/other.html"; tgz
run abc1237 < "$T/b.tgz"; check $? 4 "refuses a bundle without index.html"
[ "$(cat "$K15E109_WEB_DEST/index.html")" = new ]; check $? 0 "refused uploads leave the live copy untouched"

run rollback < /dev/null; check $? 0 "rollback"
[ "$(cat "$K15E109_WEB_DEST/index.html")" = old ] && [ "$(cat "$K15E109_WEB_DEST.old/index.html")" = new ]; check $? 0 "rollback swaps live and .old"

exit $fail
