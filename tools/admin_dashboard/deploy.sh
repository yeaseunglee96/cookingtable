#!/usr/bin/env bash
# 관리자 대시보드를 팀 서버 /var/www/admin_dashboard/ 에 올린다(/admin/ 으로 보임, Nginx 비밀번호).
# 이전 판은 /var/www/admin_dashboard.bak-<시각>/ 으로 남긴다. 되돌리기: 두 폴더 이름을 바꾼다.
#
#   K15_KEY=<서버 키 파일 경로> bash tools/admin_dashboard/deploy.sh
#
# 키 파일 경로와 비밀번호는 저장소에 적지 않는다. 데이터는 먼저 build_data.py로 새로 만든다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
FILES=(index.html uploads.html uploads.css uploads.js stats.html stats_view.css stats_view.js recruitment.css recruitment.js rewards.css rewards.js app.css app.js theme.js story.js data.js server.css server_view.js widgets.css widgets.js jobs.css jobs_view.js overview.css overview_view.js progress_kit.css flow_diagram.css flow_diagram.js improvement_loop.js method_cards.css method_cards.js story_methods.js labeling.css labeling_view.js claims_view.css claims_view.js servers.html servers.css servers.js assets/fonts/GoogleSansFlex-latin.woff2 assets/fonts/LINESeedKR-Rg.woff2 assets/fonts/LINESeedKR-Bd.woff2 assets/fonts/GoogleSansFlex-OFL.txt feedback.css feedback_view.js errors.css errors_view.js tree.css tree_data.js tree_view.js)
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="/tmp/admin_dashboard-$STAMP"

cd "$HERE"
node --check app.js && node --check stats_view.js && node --check recruitment.js && node --check rewards.js && node --check widgets.js && node --check server_view.js && node --check jobs_view.js && node --check overview_view.js && node --check flow_diagram.js && node --check improvement_loop.js && node --check method_cards.js && node --check story_methods.js && node --check story.js && node --check labeling_view.js && node --check claims_view.js && node --check feedback_view.js && node --check errors_view.js && node --check tree_data.js && node --check tree_view.js
tar -cf - "${FILES[@]}" | ssh -i "$K15_KEY" "$HOST" "mkdir -p '$TMP' && tar -xf - -C '$TMP'"
ssh -i "$K15_KEY" "$HOST" "set -e
  sudo chown -R root:root '$TMP'; sudo find '$TMP' -type d -exec chmod 755 {} +; sudo find '$TMP' -type f -exec chmod 644 {} +
  if [ -d /var/www/admin_dashboard ]; then sudo mv /var/www/admin_dashboard /var/www/admin_dashboard.bak-$STAMP; fi
  sudo mv '$TMP' /var/www/admin_dashboard
  # 작업 관리자 값(tools/job_monitor 수집기)이 쌓이는 곳. 새 판으로 바꿔도 링크만 다시 건다
  if [ -d /var/lib/robotable-monitor/live ]; then sudo ln -sfn /var/lib/robotable-monitor/live /var/www/admin_dashboard/live; fi
  ls /var/www | grep -c '^admin_dashboard.bak-' || true"
echo "올림: /var/www/admin_dashboard ($STAMP, 커밋 $(git -C "$HERE" rev-parse --short=9 HEAD))"
