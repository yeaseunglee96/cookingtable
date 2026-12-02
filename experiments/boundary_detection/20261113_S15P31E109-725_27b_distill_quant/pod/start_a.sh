#!/usr/bin/env bash
# 마디 4-18 포드 A(A100 80GB). 볼륨 s15p31e109-725-27b-distill-quant/ 아래에만 쓴다.
# 읽기만: 27B(hf-435), 4-15 어댑터(s15p31e109-716-…/out/train/adapter), 채점 사진(s15p31e109-701-apifree/data.tar), 4-7 포드 코드.
# (1) 어댑터를 bf16 27B에 합침 (2) (나) 4비트 W4A16으로 양자화해 볼륨 tmp_w4/에 올리고 W4_READY (포드 B가 받아 잼)
# (3) (가) 합친 모델을 vLLM --quantization fp8로 띄워 23편 한 편씩(4-7 run_pod.py 그대로) + 동시 4건 참고값. 끝나면 스스로 삭제.
set -u
R=/workspace/s15p31e109-725-27b-distill-quant; L=$R/logs_a; mkdir -p "$L"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out_a"; (cd /root/out && tar -cf - . | tar -xf - -C "$R/out_a"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
mkdir -p /root/out /root/data
( sleep $(( ${LIMIT_MIN:-180} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
W=/root/code; mkdir -p $W; cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/
sha256sum $W/app_flow.py $W/run_pod.py $W/app_prompts/* /workspace/s15p31e109-716-27b-sonnet-distill/out/train/adapter/* > "$L/code_sha256.txt"
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft pillow"; echo "rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
( timeout 1500 bash -c "uv venv -q /root/venv-q && VIRTUAL_ENV=/root/venv-q uv pip install -q llmcompressor==0.15.0 pillow"; echo "rc=$?" ) > "$L/pip_q.log" 2>&1 &
PQ=$!
M=/root/hf/q27; mkdir -p $M; cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654/. $M/; mark copy27_rc_$?
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
wait $PV; mark pip_done; wait $PQ; mark pip_q_done
export VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|compressed-tensors)==" > "$L/versions.txt"
VIRTUAL_ENV=/root/venv-q uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|llmcompressor|compressed-tensors)==" > "$L/versions_q.txt"
/root/venv/bin/python $W/merge.py $M /workspace/s15p31e109-716-27b-sonnet-distill/out/train/adapter /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
[ -f /root/merged/config.json ] || { selfstop merge_failed; sleep infinity; }
rm -rf $M
# (나) 4비트
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True /root/venv-q/bin/python $W/quant_w4.py /root/merged /root/w4 > "$L/quant_w4.log" 2>&1; RC=$?; mark quant_w4_rc_$RC
if [ $RC -eq 0 ] && [ -f /root/w4/config.json ]; then
  (cd /root/w4 && sha256sum * > "$L/w4_sha256.txt")
  mkdir -p $R/tmp_w4 && cp -r /root/w4/. $R/tmp_w4/ && sync && touch $R/W4_READY; mark w4_upload_rc_$?
else
  touch $R/W4_FAILED
fi
# (가) 8비트: 합친 bf16을 vLLM이 띄울 때 FP8로 양자화(가중치 FP8, Ampere는 Marlin 커널)
export PATH=/root/venv/bin:$PATH
serve() {  # $@ = 추가 인자
  echo "vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm $*" > "$L/cmd_fp8.txt"
  vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm "$@" > "$L/vllm_fp8.log" 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && return 0; kill -0 $VP 2>/dev/null || return 1; sleep 2; done; return 1
}
serve --quantization fp8 || { mark fp8_serve_failed; selfstop fp8_serve_failed; sleep infinity; }
mark fp8_ready; nvidia-smi --query-gpu=memory.used --format=csv,noheader > "$L/fp8_after_load.txt"
python $W/run_pod.py --path b --data /root/data --out /root/out/fp8 --phases seq > "$L/run_fp8.log" 2>&1; mark run_fp8_rc_$?; save
python $W/conc4.py --data /root/data --out /root/out/fp8/conc4 > "$L/conc4_fp8.log" 2>&1; mark conc4_fp8_rc_$?; save
touch $R/DONE_A; mark DONE
selfstop done
sleep infinity
