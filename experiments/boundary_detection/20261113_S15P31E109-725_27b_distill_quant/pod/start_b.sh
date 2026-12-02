#!/usr/bin/env bash
# 마디 4-18 포드 B(RTX PRO 4500 32GB 등 싼 GPU). (나) 4비트 W4A16 판을 볼륨 tmp_w4/에서 받아 4-7 설정으로 띄우고 23편 한 편씩 + 동시 4건 참고값.
# 끝나면 볼륨의 tmp_w4/를 지우고(만드는 법과 해시는 logs_a/w4_sha256.txt·코드에 남음) 스스로 삭제.
set -u
R=/workspace/s15p31e109-725-27b-distill-quant; L=$R/logs_b; mkdir -p "$L"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out_b"; (cd /root/out && tar -cf - . | tar -xf - -C "$R/out_b"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
mkdir -p /root/out /root/data
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
W=/root/code; mkdir -p $W; cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip.log" 2>&1
mark pip_done
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
for i in $(seq 1 540); do [ -f $R/W4_READY ] || [ -f $R/W4_FAILED ] && break; sleep 10; done
[ -f $R/W4_READY ] || { selfstop no_w4; sleep infinity; }
mkdir -p /root/w4 && cp -r $R/tmp_w4/. /root/w4/; mark w4_copy_rc_$?
(cd /root/w4 && sha256sum *) > "$L/w4_sha256_b.txt"
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|compressed-tensors)==" > "$L/versions.txt"
OK=0
for o in "--gpu-memory-utilization 0.9 --max-model-len 65536" "--gpu-memory-utilization 0.95 --max-model-len 65536" "--gpu-memory-utilization 0.95 --max-model-len 49152"; do
  echo "vllm serve /root/w4 --served-model-name q27 --port 8100 --limit-mm-per-prompt {\"image\":16} --seed 0 --max-num-seqs 32 --generation-config vllm $o" >> "$L/cmd_w4.txt"
  vllm serve /root/w4 --served-model-name q27 --port 8100 --limit-mm-per-prompt '{"image":16}' --seed 0 --max-num-seqs 32 --generation-config vllm $o >> "$L/vllm_w4.log" 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && { OK=1; break; }; kill -0 $VP 2>/dev/null || break; sleep 2; done
  [ $OK = 1 ] && { echo "$o" > "$L/w4_opts.txt"; break; }
  kill $VP 2>/dev/null; sleep 3; pkill -f "vllm serve"; sleep 8
done
[ $OK = 1 ] || { mark w4_serve_failed; selfstop w4_serve_failed; sleep infinity; }
mark w4_ready; nvidia-smi --query-gpu=memory.used --format=csv,noheader > "$L/w4_after_load.txt"
python $W/run_pod.py --path b --data /root/data --out /root/out/w4 --phases seq > "$L/run_w4.log" 2>&1; mark run_w4_rc_$?; save
python $W/conc4.py --data /root/data --out /root/out/w4/conc4 > "$L/conc4_w4.log" 2>&1; mark conc4_w4_rc_$?; save
rm -rf $R/tmp_w4; mark tmp_w4_removed
touch $R/DONE_B; mark DONE
selfstop done
sleep infinity
