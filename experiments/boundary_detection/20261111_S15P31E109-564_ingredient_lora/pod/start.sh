#!/usr/bin/env bash
# 마디 1-다-1: 2B에 언어+시각 LoRA를 가지 A, B로 학습하고, 학습 전 2B와 두 가지를 275구간 자유 답으로 판독한다.
# 볼륨의 s15p31e109-564-lora/ 아래에만 쓴다. 모델(hf-435)과 사진은 읽기만. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-564-lora
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv" "$R/DONE"
T=$L/timings.tsv
W=/root/run/lora
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { (cd $W/out && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/train $W/eval /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots /root/hf/hub/models--Qwen--Qwen3.5-2B/refs
cp -r $R/code/. $W/
tar --no-same-owner -xf /workspace/s15p31e109-564-teacher/frames.tar -C $W/train/
tar --no-same-owner -xf /workspace/s15p31e109-524-ingr/frames5.tar -C $W/eval/
mark copy_frames_done
ls $W/train $W/eval > "$L/frames_ls.txt" 2>&1
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate pillow" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
REV=15852e8c16360a2fea060d615a32b45270f8a8fc
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B/snapshots/$REV /root/hf/hub/models--Qwen--Qwen3.5-2B/snapshots/
echo -n $REV > /root/hf/hub/models--Qwen--Qwen3.5-2B/refs/main
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
ln -sfn $W/eval/frames $W/frames
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
pip list 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate) " > "$L/versions.txt"; uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|peft|vllm|accelerate)==" >> "$L/versions.txt"
export FRAMES_DIR=$W/train/frames
read_arm() { # 이름, 모델, 판(없으면 빈 값)
  local a=(--model "$2" --free 896 --pick "" --items items_opus.json --out "out/read_$1")
  [ -n "${3:-}" ] && a+=(--revision "$3")
  timeout 900 python read_vllm.py "${a[@]}" > "$L/read_$1.log" 2>&1; mark "read_$1_rc_$?"; save
}
read_arm base Qwen/Qwen3.5-2B $REV
for B in A B; do
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-50} timeout 3600 python train_ingredient.py --windows train_$B.json --out out/train_$B --vision --save-merged --lr 5e-5 --epochs 2 > "$L/train_$B.log" 2>&1
  mark "train_$B"_rc_$?
  save
  read_arm $B $W/out/train_$B/merged_ep2
  rm -rf $W/out/train_$B/merged_ep1 $W/out/train_$B/merged_ep2
done
mark DONE
touch $R/DONE
selfstop done
sleep infinity
