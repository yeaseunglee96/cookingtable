#!/usr/bin/env bash
# 팀 서버에 서비스 운영 통계 수집기를 설치하거나 갱신한다(S15P31E109-826).
#   K15_KEY=<서버 키 파일 경로> bash tools/stats_monitor/install_server.sh
# 1) 읽기 권한(grants.sql) 2) /opt/robotable-monitor/collect_stats.py 3) robotable-stats 서비스
# 화면(대시보드 #/stats, stats_view.js)은 tools/admin_dashboard/deploy.sh가 싣는다(S15P31E109-829).
# robotable-monitor 계정과 역할은 tools/job_monitor·tools/upload_monitor 설치가 먼저 만든다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
tar -cf - -C "$HERE" collect_stats.py grants.sql robotable-stats.service \
 | ssh -i "$K15_KEY" "$HOST" "set -e
  T=\$(mktemp -d); tar -xf - -C \$T; chmod 755 \$T; chmod 644 \$T/*
  id robotable-monitor >/dev/null 2>&1 || { echo 'robotable-monitor 계정이 없습니다. tools/job_monitor/install_server.sh를 먼저 실행하세요'; exit 1; }
  sudo -u postgres psql -X -q -v ON_ERROR_STOP=1 -f \$T/grants.sql
  sudo install -d -o root -g root -m 755 /opt/robotable-monitor
  sudo install -o root -g root -m 755 \$T/collect_stats.py /opt/robotable-monitor/collect_stats.py
  sudo install -o root -g root -m 644 \$T/robotable-stats.service /etc/systemd/system/robotable-stats.service
  rm -rf \$T
  sudo -u robotable-monitor python3 /opt/robotable-monitor/collect_stats.py once --out /var/lib/robotable-monitor/live/stats.json
  sudo systemctl daemon-reload
  sudo systemctl enable robotable-stats >/dev/null 2>&1
  sudo systemctl restart robotable-stats
  sleep 7; systemctl is-active robotable-stats; ls -la /var/lib/robotable-monitor/live/stats.json"
