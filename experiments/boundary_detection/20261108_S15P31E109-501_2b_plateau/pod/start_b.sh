#!/usr/bin/env bash
# 501 등록 B: 장면 해상도 448 → 640px. 장면은 375가 남긴 1초 640px 프레임(3초 격자만, frames640_501.tar).
#  b1: 499 T4 ep4 어댑터 그대로, 판독만 640px(학습 없음)   b2: a0 처방(435 ep2에서 주 창 2바퀴)을 640px로 학습 → 640px 판독
# 볼륨의 s15p31e109-501b/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-501b}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/501b
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf $R/frames640_501.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
cp -r /workspace/s15p31e109-ektrain3/out/train_t4/ckpt_ep4 /root/t4ep4
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
echo '{"b1_e3": {"model": "lora", "every": 3}}' > arms_b1.json
FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_w.py --width 640 --manifest ek_manifest.json --arms arms_b1.json --lora /root/t4ep4 --out out/read_b1 > "$L/read_b1.log" 2>&1
mark read_b1_rc_$?
save
mark train_b2_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-60} timeout 4800 python train_obj.py --windows train_std.json --width 640 --init /root/ckpt_ep2 --out out/b2 --epochs 2 > "$L/train_b2.log" 2>&1
mark train_b2_rc_$?
save
echo '{"b2_e3": {"model": "lora", "every": 3}}' > arms_b2.json
FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_w.py --width 640 --manifest ek_manifest.json --arms arms_b2.json --lora out/b2/ckpt_ep2 --out out/read_b2 > "$L/read_b2.log" 2>&1
mark read_b2_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
