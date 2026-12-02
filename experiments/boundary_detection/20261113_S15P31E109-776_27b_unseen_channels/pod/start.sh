#!/usr/bin/env bash
# S15P31E109-776: read only the 4-20 locked 59-clips with the 4-22 adapter.
set -u
R=/workspace/s15p31e109-776-27b-unseen
L=$R/logs
mkdir -p "$L" "$R/out"
T=$L/timings.tsv
ID=$(tr '\0' '\n' < /proc/1/environ | sed -n 's/^RUNPOD_POD_ID=//p')
mark() { printf '%s\t%s\n' "$(date -u +%s)" "$1" >> "$T"; sync; }
save() { cp -a /root/out/. "$R/out/" 2>/dev/null || true; sync; }
stop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep "${LIMIT_MIN:-150}m"; stop watchdog ) &
mark start
nvidia-smi --query-gpu=name,memory.total --format=csv > "$L/gpu.txt" 2>&1
W=/root/code; mkdir -p "$W" /root/locked /root/out
cp -r /workspace/s15p31e109-701-apifree/code/. "$W/"
cp /workspace/s15p31e109-727-27b-bigtrain/code/read_locked.py "$W/"
cp /workspace/s15p31e109-727-27b-bigtrain/code/merge_adapter.py "$W/"
sha256sum "$W/app_flow.py" "$W/run_pod.py" "$W/read_locked.py" "$W/merge_adapter.py" > "$L/code_sha256.txt"
tar --no-same-owner -xf /workspace/s15p31e109-727-27b-bigtrain/locked/locked_data.tar -C /root/locked
mark locked_data_ready
A=/workspace/s15p31e109-731-27b-grouping/out/train/adapter
EXP=9b5c4c5089c86b9d31b91408742a4da5d5fc2de09d26df2738925f7708049a91
GOT=$(sha256sum "$A/adapter_model.safetensors" 2>/dev/null | cut -d' ' -f1)
printf '%s\n' "$GOT" > "$L/adapter_sha256.txt"
[ "$GOT" = "$EXP" ] || { mark adapter_sha_mismatch; stop adapter_sha_mismatch; sleep infinity; }
python -m pip install -q uv > "$L/pip_uv.log" 2>&1
( timeout 1500 bash -c 'uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft accelerate pillow'; echo "rc=$?"; timeout 600 bash -c 'VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention'; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
M=/root/hf/q27
( mkdir -p "$M" && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654/. "$M/"; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
wait "$PV"; wait "$PC"
mark deps_ready
grep -q '^rc=0' "$L/pip.log" || { mark pip_failed; stop pip_failed; sleep infinity; }
grep -q '^rc=0' "$L/copy27.log" || { mark copy_failed; stop copy_failed; sleep infinity; }
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
python "$W/merge_adapter.py" --model "$M" --adapter "$A" --merged /root/merged > "$L/merge.log" 2>&1
[ -f /root/merged/config.json ] || { mark merge_failed; stop merge_failed; sleep infinity; }
mark merge_ready
vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm.log" 2>&1 &
VP=$!
for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 "$VP" 2>/dev/null || { mark vllm_died; stop vllm_died; sleep infinity; }; sleep 2; done
curl -sf localhost:8100/health >/dev/null || { mark vllm_not_ready; stop vllm_not_ready; sleep infinity; }
mark ready
( while sleep 60; do save; done ) &
python "$W/read_locked.py" /root/locked /root/out/locked --workers 4 > "$L/read_locked.log" 2>&1
RC=$?; mark "read_rc_$RC"; save; touch "$R/DONE"; sync
stop done
sleep infinity
