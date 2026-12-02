#!/usr/bin/env bash
# 팀 서버에 대시보드 개요 글 작성기를 설치하거나 갱신한다(S15P31E109-831).
#   K15_KEY=<서버 키 파일 경로> bash tools/brief_monitor/install_server.sh
# 1) 이 PC에서 Anthropic Python SDK(고정 판)를 리눅스용으로 받아 /opt/robotable-monitor/brief_lib 에 싣는다(서버에 pip이 없음)
# 2) /opt/robotable-monitor/write_brief.py 3) robotable-brief.service·timer 4) 키가 있으면 바로 한 번 써 본다
# API 키는 set_key.sh가 따로 넣는다. robotable-monitor 계정은 tools/job_monitor 설치가 먼저 만든다.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
SDK="anthropic==2.8.0"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
python -m pip install -q --disable-pip-version-check --target "$STAGE/brief_lib" \
  --platform manylinux2014_x86_64 --python-version 3.12 --implementation cp --only-binary=:all: "$SDK"
cp "$HERE/write_brief.py" "$HERE/robotable-brief.service" "$HERE/robotable-brief.timer" "$STAGE/"
tar -cf - -C "$STAGE" brief_lib write_brief.py robotable-brief.service robotable-brief.timer \
 | ssh -i "$K15_KEY" "$HOST" "set -e
  T=\$(mktemp -d); tar -xf - -C \$T; chmod -R a+rX \$T
  id robotable-monitor >/dev/null 2>&1 || { echo 'robotable-monitor 계정이 없습니다. tools/job_monitor/install_server.sh를 먼저 실행하세요'; exit 1; }
  sudo install -d -o root -g root -m 755 /opt/robotable-monitor /etc/robotable-monitor
  sudo rm -rf /opt/robotable-monitor/brief_lib.new; sudo cp -r \$T/brief_lib /opt/robotable-monitor/brief_lib.new
  sudo chown -R root:root /opt/robotable-monitor/brief_lib.new
  sudo rm -rf /opt/robotable-monitor/brief_lib; sudo mv /opt/robotable-monitor/brief_lib.new /opt/robotable-monitor/brief_lib
  sudo install -o root -g root -m 755 \$T/write_brief.py /opt/robotable-monitor/write_brief.py
  sudo install -o root -g root -m 644 \$T/robotable-brief.service /etc/systemd/system/robotable-brief.service
  sudo install -o root -g root -m 644 \$T/robotable-brief.timer /etc/systemd/system/robotable-brief.timer
  rm -rf \$T
  sudo -u robotable-monitor env PYTHONPATH=/opt/robotable-monitor/brief_lib python3 -c 'import anthropic; print(\"SDK\", anthropic.__version__)'
  sudo systemctl daemon-reload
  sudo systemctl enable --now robotable-brief.timer >/dev/null 2>&1
  if sudo test -s /etc/robotable-monitor/anthropic.env; then
    sudo systemctl start robotable-brief.service || true
    sudo journalctl -u robotable-brief.service -n 3 --no-pager -o cat
  else
    echo 'API 키가 아직 없습니다. tools/brief_monitor/set_key.sh 를 먼저 실행하세요'
  fi
  systemctl list-timers robotable-brief.timer --no-pager | head -2"
