#!/usr/bin/env bash
# 팀 서버에 업로드 실시간 확인 수집기를 설치하거나 갱신한다(S15P31E109-572).
#   K15_KEY=<서버 키 파일 경로> bash tools/upload_monitor/install_server.sh
# 1) 읽기 전용 DB 역할(grants.sql) 2) /opt/robotable-monitor/collect_uploads.py 3) robotable-uploads 서비스
# 4) 관리자 화면 파일 uploads.html·uploads.js·uploads.css를 /var/www/admin_dashboard/에 넣는다(다음 deploy.sh도 이 파일을 싣는다).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DASH="$HERE/../admin_dashboard"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
tar -cf - -C "$HERE" collect_uploads.py grants.sql robotable-uploads.service -C "$DASH" uploads.html uploads.js uploads.css \
 | ssh -i "$K15_KEY" "$HOST" "set -e
  T=\$(mktemp -d); tar -xf - -C \$T; chmod 755 \$T; chmod 644 \$T/*
  id robotable-monitor >/dev/null 2>&1 || { echo 'robotable-monitor 계정이 없습니다. tools/job_monitor/install_server.sh를 먼저 실행하세요'; exit 1; }
  sudo -u postgres psql -X -q -v ON_ERROR_STOP=1 -f \$T/grants.sql
  sudo install -d -o root -g root -m 755 /opt/robotable-monitor
  sudo install -o root -g root -m 755 \$T/collect_uploads.py /opt/robotable-monitor/collect_uploads.py
  sudo install -o root -g root -m 644 \$T/robotable-uploads.service /etc/systemd/system/robotable-uploads.service
  sudo install -o root -g root -m 644 \$T/uploads.html \$T/uploads.js \$T/uploads.css /var/www/admin_dashboard/
  rm -rf \$T
  sudo -u robotable-monitor python3 /opt/robotable-monitor/collect_uploads.py once --out /var/lib/robotable-monitor/live/uploads.json
  sudo systemctl daemon-reload
  sudo systemctl enable robotable-uploads >/dev/null 2>&1
  sudo systemctl restart robotable-uploads
  sleep 7; systemctl is-active robotable-uploads; ls -la /var/lib/robotable-monitor/live/uploads.json"
