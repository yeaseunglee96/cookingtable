#!/usr/bin/env bash
# 마디 4-19 포드(4-15 start.sh에서 볼륨 폴더 이름만 바꿈)(A100 80GB). 볼륨 s15p31e109-726-27b-distill-fp/ 아래에만 쓴다.
# 읽기만: 27B(hf-435), 채점 입력 사진(s15p31e109-701-apifree/data.tar), 4-7 코드(같은 볼륨 폴더 code/에 복사본).
# 하는 일: (1) 학습 자료·채점 사진 풀기, 27B 복사, 환경 설치 (2) train27.py로 LoRA 학습 → 어댑터 저장 → 합쳐서 /root/merged
# (3) 합친 모델을 4-7 start_b.sh와 같은 vLLM 설정으로 띄움 (4) 4-7 run_pod.py --path b --phases seq 그대로 23편 한 편씩.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-726-27b-distill-fp
L=$R/logs; mkdir -p "$L" "$R/out"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out/out_b" "$R/out/train"; (cd /root/out_b 2>/dev/null && tar -cf - . | tar -xf - -C "$R/out/out_b");
         (cd /root/out/train 2>/dev/null && tar -cf - . | tar -xf - -C "$R/out/train"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-330} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; nproc > "$L/nproc.txt"; df -h /root > "$L/df0.txt"
W=/root/code; mkdir -p $W /root/train /root/data /root/out/train /root/out_b
cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/   # 4-7이 포드에서 쓴 app_flow.py·run_pod.py·app_prompts/ 그대로 + 이 마디 코드
sha256sum $W/app_flow.py $W/run_pod.py $W/app_prompts/* > "$L/code_sha256.txt"
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft accelerate pillow"; echo "rc=$?";
  timeout 600 bash -c "VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention"; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
M=/root/hf/q27
( mkdir -p $M && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654/. $M/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
tar --no-same-owner -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark eval_data_rc_$?
wait $PV; mark pip_done; wait $PC; mark copy27_done; df -h /root > "$L/df1.txt"
# PC가 선생 답을 다 받아 train_data.tar를 올리고 TRAIN_READY를 만들 때까지 기다린다(최대 120분)
for i in $(seq 1 720); do [ -f $R/TRAIN_READY ] && break; sleep 10; done
[ -f $R/TRAIN_READY ] || { selfstop no_train_data; sleep infinity; }
tar --no-same-owner -xf $R/train_data.tar -C /root/train; mark train_data_rc_$?
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-150} \
  python $W/train27.py --model $M --data /root/train --out /root/out/train --merged /root/merged > "$L/train.log" 2>&1
RC=$?; mark train_rc_$RC; save
[ -f /root/merged/config.json ] || { selfstop train_failed; sleep infinity; }
sha256sum /root/out/train/adapter/* > "$L/adapter_sha256.txt"; cp "$L/adapter_sha256.txt" $R/out/; save
rm -rf $M; df -h /root > "$L/df2.txt"
CMD="vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm"
echo "$CMD" > "$L/cmd_q27.txt"
vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_q27.log" 2>&1 &
VP=$!
for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 2; done
mark q27_ready
python $W/run_pod.py --path b --data /root/data --out /root/out_b --phases seq > "$L/run.log" 2>&1; mark run_rc_$?
save; touch $R/DONE; mark DONE
selfstop done
sleep infinity
