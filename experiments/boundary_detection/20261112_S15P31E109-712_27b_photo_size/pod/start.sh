#!/usr/bin/env bash
# 마디 4-12 27B 포드. 볼륨 s15p31e109-712-27b-photo/ 아래에만 쓴다. 입력 사진(s15p31e109-701-apifree/data.tar)·27B(hf-435)는 읽기만.
# 하는 일: (1) 4-7 입력 사진을 받는다 (2) Qwen3.5-27B를 vLLM으로 띄운다(4-7과 같은 판·설정, 문맥 길이와 사진 수 한도만 키움)
#          (3) ORDER(예: "g6 s1 g4")의 길을 차례로, 다른 포드가 먼저 잡지 않은 길만(볼륨의 claim_<길> 폴더) run_712.py로 돌린다
# 끝나거나 LIMIT_MIN분(기본 210)이 지나면 스스로 삭제.
set -u
R=/workspace/s15p31e109-712-27b-photo
TAG=${POD_TAG:-p}
L=$R/logs_$TAG; mkdir -p "$L"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out"; (cd /root/out 2>/dev/null && tar -cf - . | tar -xf - -C "$R/out"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-210} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do echo "$(date -u +%s),$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits 2>/dev/null)" >> "$L/gpu_mem.log"; \
  curl -s localhost:8100/metrics 2>/dev/null | grep -E "^vllm:kv_cache_usage_perc" | awk -v t=$(date -u +%s) '{print t","$NF}' >> "$L/kv_usage.log"; done ) &
mark start
echo "$ID" > "$L/pod_id.txt"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
W=/root/code; mkdir -p $W /root/out /root/data; cp -r $R/code/. $W/
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PV=$!
( mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654 /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
tar -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark frames_from_701_rc_$?
wait $PV; mark pip_vllm_done; wait $PC; mark copy27_done; df -h /root > "$L/df.txt"
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|pillow)==" > "$L/versions.txt"
M=/root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654
echo "vllm serve $M --served-model-name q27 --port 8100 --max-model-len 131072 --limit-mm-per-prompt {\"image\":170} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_q27.txt"
vllm serve $M --served-model-name q27 --port 8100 --max-model-len 131072 --limit-mm-per-prompt '{"image":170}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_q27.log" 2>&1 &
VP=$!
for i in $(seq 1 900); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 2; done
mark q27_ready
nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits > "$L/mem_after_load.txt"
for V in ${ORDER:-g6 s1 g4}; do
  if mkdir $R/claim_$V 2>/dev/null; then
    echo "$TAG $ID" > $R/claim_$V/by.txt; mark "run_${V}_start"
    python $W/run_712.py --variant $V --data /root/data --out /root/out > "$L/run_$V.log" 2>&1; mark "run_${V}_rc_$?"
    save; touch $R/DONE_$V
  else
    mark "skip_${V}_claimed"
  fi
done
cp "$L/vllm_q27.log" "$L/vllm_q27_end.log" 2>/dev/null
save; mark DONE
selfstop done
sleep infinity
