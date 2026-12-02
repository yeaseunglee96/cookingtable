#!/usr/bin/env bash
# 재료 읽는 쪽 비교 시험: Qwen3.5-2B·27B 판독. 볼륨의 s15p31e109-524-ingr/ 아래에만 쓴다. 모델(hf-435)은 읽기만.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-524-ingr
L=$R/logs${TAG:-}; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/ingr
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/out/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-50} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out /root/hf/hub
cp -r $R/code/. $W/
tar --no-same-owner -xf $R/frames.tar -C $W/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
[ -n "${SKIP2:-}" ] || { mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/15852e8c16360a2fea060d615a32b45270f8a8fc /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/; }
[ -n "${SKIP27:-}" ] || { mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654 /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/; }
df -h /root > "$L/df.txt" 2>&1
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
[ -n "${SKIP2:-}" ] || timeout 900 python read_vllm.py --model Qwen/Qwen3.5-2B --revision 15852e8c16360a2fea060d615a32b45270f8a8fc --free 448,896,1280 --out out/qwen2b > "$L/read2b.log" 2>&1
mark read2b_rc_$?
save
[ -n "${SKIP27:-}" ] || timeout 1800 python read_vllm.py --model Qwen/Qwen3.5-27B --revision fc05daec18b0a78c049392ed2e771dde82bdf654 --tp ${TP:-1} --out out/qwen27b > "$L/read.log" 2>&1
mark read_rc_$?
save
mark DONE
touch $R/DONE${TAG:-}
selfstop done
sleep infinity
