#!/usr/bin/env bash
# 마디 4-20 포드(A100 80GB). VARIANT=full|half. 볼륨 s15p31e109-727-27b-bigtrain/ 아래에만 쓴다(out/$VARIANT/, logs_$VARIANT/).
# 읽기만: 27B(hf-435), 채점 입력 사진(s15p31e109-701-apifree/data.tar), 4-7 코드(s15p31e109-701-apifree/code/), 4-15 학습 코드·어댑터(s15p31e109-716-27b-sonnet-distill/).
# 하는 일(4-15 start.sh와 같은 흐름): 설치·복사 → TRAIN_READY 대기 → 4-15 train27.py로 학습(예제만 VARIANT에 따라) → 합치기 → vLLM(4-7과 같은 설정)
#   → 4-7 run_pod.py --path b --phases seq 23편 → LOCKED_READY 대기 → read_locked.py 잠근 59클립
#   → (half만) 4-15 어댑터를 합쳐 다시 띄우고 잠근 59클립 → 저장 → 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
V=${VARIANT:?}
R=/workspace/s15p31e109-727-27b-bigtrain
L=$R/logs_$V; O=$R/out/$V; mkdir -p "$L" "$O"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$O"; for d in out_b train locked locked_415; do [ -d /root/out/$d ] && (cd /root/out/$d && mkdir -p "$O/$d" && tar -cf - . | tar -xf - -C "$O/$d"); done; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-330} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; nproc > "$L/nproc.txt"; df -h /root > "$L/df0.txt"
W=/root/code; mkdir -p $W /root/train /root/data /root/locked /root/out/train /root/out/out_b /root/out/locked /root/out/locked_415
cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp /workspace/s15p31e109-716-27b-sonnet-distill/code/train27.py $W/; cp -r $R/code/. $W/
sha256sum $W/app_flow.py $W/run_pod.py $W/train27.py $W/read_locked.py $W/merge_adapter.py $W/app_prompts/* > "$L/code_sha256.txt"
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft accelerate pillow"; echo "rc=$?";
  timeout 600 bash -c "VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention"; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
M=/root/hf/q27
( mkdir -p $M && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654/. $M/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark eval_data_rc_$?
wait $PV; mark pip_done; wait $PC; mark copy27_done; df -h /root > "$L/df1.txt"
for i in $(seq 1 1080); do [ -f $R/TRAIN_READY ] && break; sleep 10; done
[ -f $R/TRAIN_READY ] || { selfstop no_train_data; sleep infinity; }
tar --no-same-owner -xf $R/train_data.tar -C /root/train; mark train_data_rc_$?
[ "$V" = half ] && cp /root/train/examples_half.json /root/train/examples.json
sha256sum /root/train/examples.json > "$L/examples_sha256.txt"
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-240} \
  python $W/train27.py --model $M --data /root/train --out /root/out/train --merged /root/merged > "$L/train.log" 2>&1
RC=$?; mark train_rc_$RC; save
[ -f /root/merged/config.json ] || { selfstop train_failed; sleep infinity; }
sha256sum /root/out/train/adapter/* > "$L/adapter_sha256.txt"; cp "$L/adapter_sha256.txt" $O/; save
[ "$V" = full ] && rm -rf $M
df -h /root > "$L/df2.txt"
serve() {  # $1 모델 폴더, $2 기록 이름. 4-7 start_b.sh와 같은 vLLM 설정
  echo "vllm serve $1 --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_$2.txt"
  vllm serve $1 --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_$2.log" 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died_$2; return 1; }; sleep 2; done
  mark ready_$2
}
serve /root/merged $V || { selfstop vllm_died; sleep infinity; }
python $W/run_pod.py --path b --data /root/data --out /root/out/out_b --phases seq > "$L/run.log" 2>&1; mark run_rc_$?
save
for i in $(seq 1 720); do [ -f $R/LOCKED_READY ] && break; sleep 10; done
if [ -f $R/LOCKED_READY ]; then
  tar --no-same-owner -xf $R/locked/locked_data.tar -C /root/locked; mark locked_data_rc_$?
  python $W/read_locked.py /root/locked /root/out/locked > "$L/locked.log" 2>&1; mark locked_rc_$?
else mark no_locked_data; fi
save
if [ "$V" = half ] && [ -f $R/LOCKED_READY ]; then
  kill $VP; sleep 20; rm -rf /root/merged
  python $W/merge_adapter.py --model $M --adapter /workspace/s15p31e109-716-27b-sonnet-distill/out/train/adapter --merged /root/merged415 > "$L/merge415.log" 2>&1; mark merge415_rc_$?
  sha256sum /workspace/s15p31e109-716-27b-sonnet-distill/out/train/adapter/* > "$L/adapter415_sha256.txt"
  serve /root/merged415 m415 && { python $W/read_locked.py /root/locked /root/out/locked_415 > "$L/locked415.log" 2>&1; mark locked415_rc_$?; }
fi
save; touch $R/DONE_$V; mark DONE
selfstop done
sleep infinity
