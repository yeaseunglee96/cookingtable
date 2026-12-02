#!/usr/bin/env bash
# 팀 서버에 작업 관리자 수집기를 설치하거나 갱신한다.
#   K15_KEY=<서버 키 파일 경로> bash tools/job_monitor/install_server.sh
# 설치 위치: /opt/robotable-monitor/monitor.py, 자료: /var/lib/robotable-monitor/{jobs,live}, 서비스: robotable-monitor
# 대시보드는 /var/www/admin_dashboard/live → /var/lib/robotable-monitor/live 링크로 읽는다(admin_dashboard/deploy.sh가 만든다).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
tar -cf - -C "$HERE" monitor.py robotable-monitor.service | ssh -i "$K15_KEY" "$HOST" "set -e
  T=\$(mktemp -d); tar -xf - -C \$T
  sudo install -d -o root -g root -m 755 /opt/robotable-monitor
  sudo install -o root -g root -m 755 \$T/monitor.py /opt/robotable-monitor/monitor.py
  # S15P31E109-421: 수집기는 sudo 없는 전용 계정으로 돈다. 폴더는 ubuntu와 그 계정이 함께 쓴다(2775).
  id robotable-monitor >/dev/null 2>&1 || sudo useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin robotable-monitor
  sudo install -d -o ubuntu -g robotable-monitor -m 2775 /var/lib/robotable-monitor /var/lib/robotable-monitor/jobs /var/lib/robotable-monitor/live
  sudo install -o root -g root -m 644 \$T/robotable-monitor.service /etc/systemd/system/robotable-monitor.service
  rm -rf \$T
  sudo systemctl daemon-reload
  sudo systemctl enable robotable-monitor >/dev/null 2>&1
  sudo systemctl restart robotable-monitor
  sudo ln -sfn /var/lib/robotable-monitor/live /var/www/admin_dashboard/live
  sleep 7; systemctl is-active robotable-monitor; ls -la /var/lib/robotable-monitor/live"
