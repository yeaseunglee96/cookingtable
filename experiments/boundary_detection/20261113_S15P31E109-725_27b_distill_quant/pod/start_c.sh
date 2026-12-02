#!/usr/bin/env bash
# 마디 4-18 (05:30 고침) 48GB급 싼 GPU 포드 하나가 길 하나를 맡는다. QPATH=fp8 → (가), QPATH=w4 → (나).
# 공통: 27B(hf-435, 볼륨에서 바로 읽음)에 4-15 어댑터를 CPU에서 합침(merge_stream.py) → /root/merged.
# (가) 합친 bf16을 vLLM --quantization fp8로 띄움. (나) llm-compressor W4A16(GPU+CPU 메모리)로 /root/w4를 만들어 띄움.
# 띄운 뒤: 4-7 run_pod.py --path b --phases seq(23편 한 편씩) → conc4.py(동시 4건 참고값). 끝나면 스스로 삭제.
set -u
R=/workspace/s15p31e109-725-27b-distill-quant; L=$R/logs_$QPATH; mkdir -p "$L"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out_$QPATH"; (cd /root/out && tar -cf - . | tar -xf - -C "$R/out_$QPATH"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
mkdir -p /root/out /root/data
( sleep $(( ${LIMIT_MIN:-180} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; free -g > "$L/ram.txt"; nproc > "$L/nproc.txt"; df -h /root > "$L/df0.txt"
W=/root/code; mkdir -p $W; cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/
AD=/workspace/s15p31e109-716-27b-sonnet-distill/out/train/adapter
B=/workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654
sha256sum $W/app_flow.py $W/run_pod.py $W/app_prompts/* $AD/* > "$L/code_sha256.txt"
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
if [ "$QPATH" = w4 ]; then
  ( timeout 1500 bash -c "uv venv -q /root/venv-q && VIRTUAL_ENV=/root/venv-q uv pip install -q llmcompressor==0.15.0 pillow torchvision"; echo "rc=$?" ) > "$L/pip_q.log" 2>&1 &
  PQ=$!
fi
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
wait $PV; mark pip_done
export VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|compressed-tensors|safetensors)==" > "$L/versions.txt"
/root/venv/bin/python $W/merge_stream.py $B $AD /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
grep -q merged_tensors "$L/merge.log" || { selfstop merge_failed; sleep infinity; }
if [ "$QPATH" = w4 ]; then
  wait $PQ; mark pip_q_done
  VIRTUAL_ENV=/root/venv-q uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|llmcompressor|compressed-tensors)==" > "$L/versions_q.txt"
  G=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1); GPU_GIB=$(( G / 1024 - 8 ))
  RAM=$(free -g | awk '/Mem:/{print $2}'); CPU_GIB=$(( RAM - 10 ))
  echo "GPU_GIB=$GPU_GIB CPU_GIB=$CPU_GIB" > "$L/quant_mem.txt"
  GPU_GIB=$GPU_GIB CPU_GIB=$CPU_GIB PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True /root/venv-q/bin/python $W/quant_w4.py /root/merged /root/w4 > "$L/quant_w4.log" 2>&1; mark quant_w4_rc_$?
  [ -f /root/w4/config.json ] || { selfstop quant_failed; sleep infinity; }
  (cd /root/w4 && sha256sum *) > "$L/w4_sha256.txt"; du -sh /root/w4 > "$L/w4_size.txt"
  rm -rf /root/merged; M=/root/w4; QARG=""
else
  M=/root/merged; QARG="--quantization fp8"
fi
export PATH=/root/venv/bin:$PATH
OK=0
for o in "--gpu-memory-utilization 0.9 --max-model-len 65536" "--gpu-memory-utilization 0.95 --max-model-len 65536" "--gpu-memory-utilization 0.95 --max-model-len 49152"; do
  echo "vllm serve $M --served-model-name q27 --port 8100 --limit-mm-per-prompt {\"image\":16} --seed 0 --max-num-seqs 32 --generation-config vllm $QARG $o" >> "$L/cmd.txt"
  vllm serve $M --served-model-name q27 --port 8100 --limit-mm-per-prompt '{"image":16}' --seed 0 --max-num-seqs 32 --generation-config vllm $QARG $o >> "$L/vllm.log" 2>&1 &
  VP=$!
  for i in $(seq 1 900); do curl -sf localhost:8100/health >/dev/null && { OK=1; break; }; kill -0 $VP 2>/dev/null || break; sleep 2; done
  [ $OK = 1 ] && { echo "$o" > "$L/opts.txt"; break; }
  kill $VP 2>/dev/null; sleep 3; pkill -f "vllm serve"; sleep 8
done
[ $OK = 1 ] || { mark serve_failed; selfstop serve_failed; sleep infinity; }
mark ready; nvidia-smi --query-gpu=memory.used --format=csv,noheader > "$L/after_load.txt"
python $W/run_pod.py --path b --data /root/data --out /root/out/$QPATH --phases seq > "$L/run.log" 2>&1; mark run_rc_$?; save
python $W/conc4.py --data /root/data --out /root/out/$QPATH/conc4 > "$L/conc4.log" 2>&1; mark conc4_rc_$?; save
touch $R/DONE_$QPATH; mark DONE
selfstop done
sleep infinity
