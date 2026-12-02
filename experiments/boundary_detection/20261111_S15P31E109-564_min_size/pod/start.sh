#!/usr/bin/env bash
# 마디 4-3: 채택한 재료 읽는 방식(1-다-3 가지 (가))을 고르기 사진 크기 다섯 가지로 판독한다. 4-2 pod/start.sh를 본떴고 사진 묶음과 판독 한 번만 바꿨다.
#   목록 = 4-2 휴대폰 조건과 같은 448 사진(영상마다 25장), 한 번만 만든다
#   고르기 = 휴대폰 사진(1280x720 품질 15)을 긴 변 448/560/672/784/896으로 줄여 품질 75. 같은 목록으로 다섯 번
# 볼륨의 s15p31e109-564-minsize/ 아래에만 쓴다. 기본 모델(hf-435)과 1-다-1 어댑터는 읽기만.
# 끝나거나 LIMIT_MIN분(기본 90)이 지나면 스스로 삭제한다. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-minsize
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/min
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { (cd $W/out && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-90} * 60 )); selfstop watchdog ) &
mark start
which runpodctl > "$L/runpodctl.txt" 2>&1
mkdir -p $W/out $W/min /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
tar --no-same-owner -xf $R/frames_min.tar -C $W/min/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
REV=15852e8c16360a2fea060d615a32b45270f8a8fc
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/$REV /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/
echo -n $REV > /root/hf/hub/models--Qwen--Qwen3.5-2B/refs/main
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" > "$L/versions.txt"
timeout 900 python merge_adapter.py --adapter /workspace/s15p31e109-564-lora/out/train_A/ckpt_ep2 --out $W/out/merged_ga > "$L/merge_ga.log" 2>&1; mark merge_ga_rc_$?
# read_vllm.py는 frames/<폭>/... 를 읽는다. frames/448은 목록과 448 고르기에 같이 쓰인다(같은 사진).
ln -sfn $W/min $W/frames
timeout 1500 python read_vllm.py --model $W/out/merged_ga --free "" --pick "448,560,672,784,896" --out out/read_min > "$L/read_min.log" 2>&1; mark "read_min_rc_$?"; save
rm -rf $W/out/merged_ga
mark DONE
touch $R/DONE
selfstop done
sleep infinity
