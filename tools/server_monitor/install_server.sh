#!/usr/bin/env bash
# 팀 서버에 서버 화면 수집기를 설치하거나 갱신한다(S15P31E109-847).
#   K15_KEY=<서버 키 파일 경로> bash tools/server_monitor/install_server.sh
# 1) 읽기 권한(grants.sql) 2) /opt/robotable-monitor/collect_server.py 3) 판독 주소 설정 4) robotable-server 서비스
# 화면(대시보드 #/server, server_view.js)은 tools/admin_dashboard/deploy.sh가 싣는다.
# Runpod 키는 이 스크립트가 다루지 않는다. 넣을 때는 README의 「Runpod 키」 절을 따른다(값을 출력하지 않는다).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
tar -cf - -C "$HERE" collect_server.py gpu_ingest.py grants.sql robotable-server.service robotable-gpu-ingest.service \
 | ssh -i "$K15_KEY" "$HOST" "set -e
  T=\$(mktemp -d); tar -xf - -C \$T; chmod 755 \$T; chmod 644 \$T/*
  id robotable-monitor >/dev/null 2>&1 || { echo 'robotable-monitor 계정이 없습니다. tools/job_monitor/install_server.sh를 먼저 실행하세요'; exit 1; }
  sudo -u postgres psql -X -q -v ON_ERROR_STOP=1 -f \$T/grants.sql
  sudo install -d -o root -g root -m 755 /opt/robotable-monitor /etc/robotable-monitor
  sudo install -o root -g root -m 755 \$T/collect_server.py /opt/robotable-monitor/collect_server.py
  sudo install -o root -g root -m 644 \$T/robotable-server.service /etc/systemd/system/robotable-server.service
  # S15P31E109-933: Pod가 보낸 GPU 상태 수신. 토큰 파일이 있을 때만 켠다(README 「Pod VRAM」 절)
  sudo install -o root -g root -m 755 \$T/gpu_ingest.py /opt/robotable-monitor/gpu_ingest.py
  sudo install -o root -g root -m 644 \$T/robotable-gpu-ingest.service /etc/systemd/system/robotable-gpu-ingest.service
  # 판독 주소만 옮긴다(키 아님). app-service 설정이 바뀌면 이 스크립트를 다시 돌린다
  sudo sh -c 'grep ^READ_BASE_URL= /etc/robotable-app/app-service.env | sed s/^READ_BASE_URL=/READER_BASE_URL=/ > /etc/robotable-monitor/server.env'
  sudo chmod 644 /etc/robotable-monitor/server.env
  rm -rf \$T
  sudo systemctl daemon-reload
  sudo systemctl enable robotable-server >/dev/null 2>&1
  sudo systemctl restart robotable-server
  if sudo test -f /etc/robotable-monitor/gpu-ingest.env; then sudo systemctl enable robotable-gpu-ingest >/dev/null 2>&1; sudo systemctl restart robotable-gpu-ingest; fi
  sleep 40; systemctl is-active robotable-server; ls -la /var/lib/robotable-monitor/live/server.json"
