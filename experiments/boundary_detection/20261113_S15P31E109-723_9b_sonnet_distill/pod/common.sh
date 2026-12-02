# start_t.sh·start_e.sh가 같이 쓰는 틀(4-13 start_s.sh와 같은 저장·스스로 삭제·GPU 기록). 키·토큰은 다루지 않는다.
R=/workspace/s15p31e109-723-9b-distill; L=$R/logs_$TAG; mkdir -p "$L"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out"; (cd /root/out 2>/dev/null && tar -cf - . | tar -xf - -C "$R/out"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-180} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do echo "$(date -u +%s),$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader 2>/dev/null)" >> "$L/gpu_mem.log"; done ) &
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; nproc > "$L/nproc.txt"; df -h /root > "$L/df0.txt"
mark start
W=/root/code; mkdir -p $W /root/out /root/hf; cp -r $R/code/. $W/
sha256sum $W/*.py $W/app_prompts/* > "$L/code_sha256.txt"
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
# 4-15와 같은 환경: vLLM 0.33.0(4-7·4-13과 같은 판) + peft·accelerate + flash-linear-attention(Qwen3.5 선형 주의층 학습용)
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft accelerate pillow 'huggingface_hub[hf_transfer]'"; echo "rc=$?";
  timeout 600 bash -c "VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention"; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1
mark pip_done
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
# Qwen3.5-9B, 4-13과 같은 고정 판. 포드 디스크에 받는다(볼륨에 두지 않음)
REV=c202236235762e1c871ad0ccb60c8ee5ba337b9a
HF_HUB_ENABLE_HF_TRANSFER=1 HF_HOME=/root/hf timeout 1800 /root/venv/bin/python -c "import sys; from huggingface_hub import snapshot_download as s; print(s('Qwen/Qwen3.5-9B', revision=sys.argv[1]))" $REV > "$L/dl.log" 2>&1; mark dl_rc_$?
M=/root/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/$REV
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
