#!/usr/bin/env bash
# 개요 글 작성기가 쓸 Anthropic API 키를 팀 서버 /etc/robotable-monitor/anthropic.env(root만 읽음, 600)에 넣는다(S15P31E109-831).
#   K15_KEY=<서버 키 파일 경로> bash tools/brief_monitor/set_key.sh
# 이 PC의 환경 변수 ANTHROPIC_API_KEY를 읽어 ssh 표준 입력으로만 넘긴다. 화면·명령줄·로그에 키를 찍지 않는다.
set -euo pipefail
HOST="${K15_HOST:-ubuntu@k15e109.p.ssafy.io}"
: "${K15_KEY:?K15_KEY 에 서버 키 파일 경로를 넣어 주세요}"
KEY="${ANTHROPIC_API_KEY:-}"
if [ -z "$KEY" ] && command -v powershell.exe >/dev/null; then
  KEY="$(powershell.exe -NoProfile -Command "[Environment]::GetEnvironmentVariable('ANTHROPIC_API_KEY','User')" | tr -d '\r\n')"
fi
[ -n "$KEY" ] || { echo 'ANTHROPIC_API_KEY 를 찾지 못했습니다'; exit 1; }
printf 'ANTHROPIC_API_KEY=%s\n' "$KEY" | ssh -i "$K15_KEY" "$HOST" "set -e
  sudo install -d -o root -g root -m 755 /etc/robotable-monitor
  sudo sh -c 'umask 077; cat > /etc/robotable-monitor/anthropic.env.new && mv /etc/robotable-monitor/anthropic.env.new /etc/robotable-monitor/anthropic.env'
  sudo chmod 600 /etc/robotable-monitor/anthropic.env; sudo chown root:root /etc/robotable-monitor/anthropic.env
  sudo stat -c '%a %U %s바이트' /etc/robotable-monitor/anthropic.env"
echo "키를 넣었습니다(값은 출력하지 않음)."
