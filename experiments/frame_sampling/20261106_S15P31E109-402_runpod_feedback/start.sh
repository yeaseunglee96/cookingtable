#!/usr/bin/env bash
# 볼륨 안 이 실행의 경로에만 기록. 외부 제어기와 별도로 자기 종료를 시도한다.
set -eu
ROOT=${FEEDBACK_ROOT:-/workspace/feedback402/20261106_v1}
LOG=$ROOT/logs
OUT=$ROOT/out
mkdir -p "$LOG" "$OUT"
ID=${RUNPOD_POD_ID:-}
shutdown() {
  sync
  if [ -n "$ID" ]; then
    runpodctl remove pod "$ID" >"$LOG/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >>"$LOG/self_stop.log" 2>&1 || true
  fi
}
( sleep "${LIMIT_SECONDS:-5400}"; echo watchdog > "$ROOT/STOP"; shutdown ) &
trap 'rc=$?; echo "$rc" > "$ROOT/EXIT_CODE"; sync; shutdown' EXIT
exec >"$LOG/start.log" 2>&1
date -u +%FT%TZ
mkdir -p /root/feedback402/code /root/feedback402/frames /root/hf/hub
cp -r "$ROOT/code/." /root/feedback402/code/
tar --no-same-owner -xf /workspace/s15p31e109-435/day2/frames_dev10_1s.tar -C /root/feedback402/frames
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
python -m pip install -q uv
timeout 1200 bash -c 'uv venv -q /root/feedback402/venv && uv pip install --python /root/feedback402/venv/bin/python vllm==0.33.0 pillow' >"$LOG/install.log" 2>&1
export HF_HOME=/root/hf HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 VLLM_USE_FLASHINFER_SAMPLER=0 PYTHONUNBUFFERED=1
timeout 3900 /root/feedback402/venv/bin/python /root/feedback402/code/run_gpu.py \
  --frames /root/feedback402/frames \
  --adapter /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 \
  --out "$OUT" >"$LOG/run.log" 2>&1
