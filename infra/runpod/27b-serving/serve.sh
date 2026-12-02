#!/usr/bin/env bash
# 단일 48GB Pod의 비공개 27B 서버. 외부 포트는 인증 프록시 8100만 노출한다.
set -euo pipefail
: "${RUNPOD_PROXY_KEY:?Pod 생성 시 비밀 키를 환경 변수로 전달해야 합니다}"
ROOT=/workspace/robotable-27b
mkdir -p "$ROOT" /workspace/hf
export HF_HOME=/workspace/hf
export HF_HUB_DISABLE_TELEMETRY=1
if command -v uv >/dev/null 2>&1; then
  uv pip install --system --break-system-packages 'vllm==0.33.0' 'huggingface_hub>=0.36,<2' > "$ROOT/install.log" 2>&1
else
  python3 -m pip install --no-cache-dir 'vllm==0.33.0' 'huggingface_hub>=0.36,<2' > "$ROOT/install.log" 2>&1
fi
# S15P31E109-933: GPU 상태(VRAM 포함)를 앱 서버 대시보드로 보낸다. 설정 파일이 없으면 바로 끝나고, 실패해도 판독과 무관하다
if [ -f "$ROOT/gpu-report.env" ]; then
  nohup python3 "$(dirname "$0")/gpu_reporter.py" >> "$ROOT/gpu-reporter.log" 2>&1 < /dev/null &
fi
exec python3 "$(dirname "$0")/proxy.py"
