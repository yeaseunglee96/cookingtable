#!/usr/bin/env bash
set -eu
ROOT=$S4_ROOT
mkdir -p "$ROOT/logs" "$ROOT/out"
exec >"$ROOT/logs/start.log" 2>&1
python "$ROOT/code/self_guard.py" >"$ROOT/logs/guard.log" 2>&1 &
trap 'rc=$?; echo "$rc" > "$ROOT/EXIT_CODE"; sync' EXIT
for i in $(seq 1 20); do
  [ ! -f "$ROOT/AUTH_FAILED" ] || exit 81
  [ ! -f "$ROOT/out/self_auth.json" ] || break
  sleep 1
done
[ -f "$ROOT/out/self_auth.json" ] || exit 82
mkdir -p /root/s4code /root/hf/hub
cp -r "$ROOT/code/." /root/s4code/
if [ -z "${S3_REUSE_ROOT:-}" ]; then
 mkdir -p /root/day8_frames
 cp -r /workspace/s15p31e109-435/day1/frames/. /root/day8_frames/
 for archive in /workspace/s15p31e109-435/day6/ov_frames.tar /workspace/s15p31e109-435/day9/day9_frames.tar; do
   tar --no-same-owner -xf "$archive" -C /root/
 done
 cp -rn /root/ov_frames/. /root/day8_frames/
 cp -rn /root/day9_frames/. /root/day8_frames/
 tar --no-same-owner -xf /workspace/s15p31e109-435/day8/day8_frames.tar -C /root/
else
 cp "$S3_REUSE_ROOT/out/s3_rows.json" "$ROOT/out/s3_rows.json"
 cp "$S3_REUSE_ROOT/out/s3_failures.json" "$ROOT/out/s3_failures.json"
fi
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
python -m pip install -q uv
timeout 900 bash -c 'uv venv -q /root/s4venv && uv pip install --python /root/s4venv/bin/python vllm==0.33.0 peft accelerate pillow ninja' >"$ROOT/logs/install.log" 2>&1
export PATH=/root/s4venv/bin:$PATH
export HF_HOME=/root/hf HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 VLLM_USE_FLASHINFER_SAMPLER=0 PYTHONUNBUFFERED=1
if [ -z "${S3_REUSE_ROOT:-}" ]; then
 /root/s4venv/bin/python /root/s4code/read_s3.py >"$ROOT/logs/s3.log" 2>&1
else
 /root/s4venv/bin/python /root/s4code/verify_reuse.py >"$ROOT/logs/reuse.log" 2>&1
fi
if [ -z "${S4_TRAIN_ROOT:-}" ]; then
 /root/s4venv/bin/python /root/s4code/train.py >"$ROOT/logs/train.log" 2>&1
else
 cp "$S4_TRAIN_ROOT/../train_report.json" "$ROOT/out/train_report.json"
 cp "$S4_TRAIN_ROOT/../training_examples.json" "$ROOT/out/training_examples.json"
 /root/s4venv/bin/python /root/s4code/verify_training.py >"$ROOT/logs/reuse_train.log" 2>&1
fi
/root/s4venv/bin/python /root/s4code/evaluate.py >"$ROOT/logs/evaluate.log" 2>&1
