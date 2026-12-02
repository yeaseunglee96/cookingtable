#!/usr/bin/env bash
# 추가 등록 12(7사이클): T6 = 6사이클 T5 ep2에서 EK100 Luna 1초 간격 8장 창으로 1바퀴(학생이 1초로 읽도록). 시험 58편을 1초·3초로 판독.
# 볼륨의 s15p31e109-ektrain7/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-ektrain7}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/ektrain7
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
tar -xf $R/train_frames_e1.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-ektrain6/out/train_t5/ckpt_ep2 /root/t5ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/ek_manifest.json
mark train_t6_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=60 timeout 4200 python train_ek.py --windows train_ek_luna_e1.json --init /root/t5ep2 --out out/train_t6 --lr 3e-5 --epochs 1 > "$L/train_t6.log" 2>&1
mark train_t6_rc_$?
save
for ev in 1 3; do
  echo "{\"t6ep1_e${ev}\": {\"model\": \"lora\", \"every\": ${ev}}}" > arms_t6$ev.json
  timeout 1500 python read_ek.py --manifest ek_manifest.json --arms arms_t6$ev.json --lora out/train_t6/ckpt_ep1 --out out/read_t6e$ev > "$L/read_t6e$ev.log" 2>&1
  mark read_t6e${ev}_rc_$?
  save
done
echo '{"t5ep2_e1": {"model": "lora", "every": 1}}' > arms_t5e1.json
timeout 1500 python read_ek.py --manifest ek_manifest.json --arms arms_t5e1.json --lora /root/t5ep2 --out out/read_t5e1 > "$L/read_t5e1.log" 2>&1
mark read_t5e1_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
