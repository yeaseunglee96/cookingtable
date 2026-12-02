#!/usr/bin/env bash
# 501 사이클 A(등록 A). ARMS 환경 변수에 적힌 갈래만 차례로 학습 → 시험 58편 3초 판독. pod 두 대가 갈래를 나눠 맡는다.
#  a0: 주 창만(대조, 499 T1 처방을 826창에 다시)   a1: + 대상 토큰 가중 3   a2: + 대상 고르기 보조 창   a3: a1+a2 + LoRA r128(합친 모델)
# 볼륨의 s15p31e109-501a/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-501a}
TAG=${TAG:-x}
L=$R/logs_$TAG; O=$R/out_$TAG; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/501a
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-200} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain/train_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain6/train_more_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
for a in ${ARMS}; do
  case $a in
    a0) X="" ;;
    a1) X="--obj-weight 3" ;;
    a2) X="--mc train_mc.json" ;;
    a3) X="--mc train_mc.json --obj-weight 3 --rank 128 --lr 1e-4" ;;
  esac
  mark train_${a}_start
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-80} timeout 6000 python train_obj.py --windows train_std.json $X --init /root/ckpt_ep2 --out out/$a --epochs 2 > "$L/train_$a.log" 2>&1
  mark train_${a}_rc_$?
  save
  echo "{\"${a}_e3\": {\"model\": \"lora\", \"every\": 3}}" > arms_$a.json
  if [ -d out/$a/merged_ep2 ]; then
    echo "{\"${a}_e3\": {\"model\": \"base\", \"every\": 3}}" > arms_$a.json
    FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_ek.py --model out/$a/merged_ep2 --revision "" --manifest ek_manifest.json --arms arms_$a.json --out out/read_$a > "$L/read_$a.log" 2>&1
  else
    FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_ek.py --manifest ek_manifest.json --arms arms_$a.json --lora out/$a/ckpt_ep2 --out out/read_$a > "$L/read_$a.log" 2>&1
  fi
  mark read_${a}_rc_$?
  save
done
mark DONE
touch $R/DONE_$TAG
selfstop done
sleep infinity
