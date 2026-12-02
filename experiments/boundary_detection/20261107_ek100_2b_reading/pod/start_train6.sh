#!/usr/bin/env bash
# 추가 등록 11(6사이클): T5 = 435 ep2에서 EK100 Luna 창(105+추가 구간) + AI100 Luna 창(435 day9)을 섞어 언어 LoRA 4바퀴. 시험 58편 판독.
# 볼륨의 s15p31e109-ektrain6/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-ektrain6}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/ektrain6
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r /workspace/s15p31e109-ektrain/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain/train_frames.tar -C $W/frames/
tar -xf $R/train_more_frames.tar -C $W/frames/
A=/workspace/s15p31e109-435
cp -rn $A/day1/frames/. $W/frames/ 2>/dev/null
for t in $A/day6/ov_frames.tar:ov_frames $A/day8/day8_frames.tar:day8_frames $A/day9/day9_frames.tar:day9_frames; do tar -xf ${t%%:*} -C /root/ && cp -rn /root/${t#*:}/. $W/frames/; done
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
python mix_windows.py train_ek_luna.json $A/day9/code/day9_lora/train_windows.json train_mix.json > "$L/mix.log" 2>&1
mark train_t5_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=100 timeout 6600 python train_ek.py --windows train_mix.json --init /root/ckpt_ep2 --out out/train_t5 --lr 5e-5 --epochs 3 > "$L/train_t5.log" 2>&1
mark train_t5_rc_$?
save
for e in 1 2 3; do
  [ -d out/train_t5/ckpt_ep$e ] || continue
  echo "{\"t5ep${e}_e3\": {\"model\": \"lora\", \"every\": 3}}" > arms_t5$e.json
  FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_ek.py --manifest ek_manifest.json --arms arms_t5$e.json --lora out/train_t5/ckpt_ep$e --out out/read_t5$e > "$L/read_t5$e.log" 2>&1
  mark read_t5${e}_rc_$?
  save
done
mark DONE
touch $R/DONE
selfstop done
sleep infinity
