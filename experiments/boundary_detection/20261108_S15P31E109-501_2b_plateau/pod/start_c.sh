#!/usr/bin/env bash
# 501 등록 C: 640px + 1초 간격 판독, 640px 4바퀴 학습.
#  c1: 499 T6 ep1(1초 학생, 448 학습) 어댑터로 1초 간격 640px 판독(학습 없음)
#  c3: 501 b2 어댑터(640 학습, 3초)로 1초 간격 640px 판독(학습 없음)
#  c2: b2 처방을 4바퀴로(640) → 3초 640px 판독(4바퀴 끝 하나만)
# 볼륨의 s15p31e109-501c/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-501c}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/501c
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-501b/frames640_501.tar -C $W/frames/
tar -xf $R/frames640_e1_test.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
cp -r /workspace/s15p31e109-ektrain7/out/train_t6/ckpt_ep1 /root/t6ep1
cp -r /workspace/s15p31e109-501b/out/b2/ckpt_ep2 /root/b2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
rd() { FRAMES_MANIFEST=$W/ek_manifest.json timeout 1500 python read_w.py --width 640 --manifest ek_manifest.json --arms arms_$1.json --lora $2 --out out/read_$1 > "$L/read_$1.log" 2>&1; mark read_$1_rc_$?; save; }
echo '{"c1_e1": {"model": "lora", "every": 1}}' > arms_c1.json; rd c1 /root/t6ep1
echo '{"c3_e1": {"model": "lora", "every": 1}}' > arms_c3.json; rd c3 /root/b2
mark train_c2_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-50} timeout 4200 python train_obj.py --windows train_std.json --width 640 --init /root/ckpt_ep2 --out out/c2 --epochs 4 > "$L/train_c2.log" 2>&1
mark train_c2_rc_$?
save
E=$(ls -d out/c2/ckpt_ep* 2>/dev/null | sort -V | tail -1)
echo '{"c2_e3": {"model": "lora", "every": 3}}' > arms_c2.json; [ -n "$E" ] && rd c2 $E
mark DONE
touch $R/DONE
selfstop done
sleep infinity
