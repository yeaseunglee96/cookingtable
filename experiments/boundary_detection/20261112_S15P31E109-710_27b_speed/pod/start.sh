#!/usr/bin/env bash
# 마디 4-10 27B 포드. 볼륨 s15p31e109-710-27b/ 아래에만 쓴다. 입력 사진(s15p31e109-701-apifree/data.tar)·27B(hf-435)는 읽기만.
# 하는 일: (1) 4-7 (나)와 같은 vLLM·27B를 띄운다 (2) run_710.py로 세 길 (3) 끝나거나 LIMIT_MIN분(기본 210)이 지나면 스스로 삭제.
# 4-7 pod/start_b.sh·common.sh를 바탕으로 했다. vLLM 띄우는 명령은 4-7과 한 글자도 다르지 않다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-710-27b; L=$R/logs; mkdir -p "$L"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out"; (cd /root/out 2>/dev/null && tar -cf - . | tar -xf - -C "$R/out"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-210} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
which runpodctl > "$L/runpodctl.txt" 2>&1
mark start
W=/root/code; mkdir -p $W /root/out /root/data; cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PV=$!
( mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654 /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
wait $PV; mark pip_vllm_done; wait $PC; mark copy27_done; df -h /root > "$L/df.txt"
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv-vllm uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
M=/root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654
echo "vllm serve $M --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_q27.txt"
vllm serve $M --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_q27.log" 2>&1 &
VP=$!
for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 2; done
mark q27_ready
python $W/run_710.py --data /root/data --out /root/out --plan "${PLAN:-a:seq,b:seq,a:conc,b:conc,c:seq,c:conc}" > "$L/run.log" 2>&1; mark run_rc_$?
save; touch $R/DONE; mark DONE
selfstop done
sleep infinity
