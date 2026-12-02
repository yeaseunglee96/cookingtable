#!/usr/bin/env bash
# 추가 등록 14(9사이클): 27B 학생 = Qwen3.5-27B에 언어 LoRA(r16)를 EK100 Luna 3초 창 826개로 1바퀴(70분 상한). 시험 58편 3초 판독.
# 볼륨의 s15p31e109-ektrain9/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-ektrain9}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/ektrain9
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged*' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r /workspace/s15p31e109-ektrain6/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain/train_frames.tar -C $W/frames/
tar -xf /workspace/s15p31e109-ektrain6/train_more_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B /root/hf/hub/
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/ek_manifest.json
M27="--model Qwen/Qwen3.5-27B --revision fc05daec18b0a78c049392ed2e771dde82bdf654"
mark train_t7_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-70} timeout 5400 python train_ek.py $M27 --windows train_ek_luna.json --out out/train_t7 --lr 5e-5 --epochs 1 > "$L/train_t7.log" 2>&1
mark train_t7_rc_$?
save
echo '{"t7ep1_e3": {"model": "lora", "every": 3}}' > arms_t7.json
timeout 1500 python read_ek.py $M27 --manifest ek_manifest.json --arms arms_t7.json --lora out/train_t7/ckpt_ep1 --out out/read_t7 > "$L/read_t7.log" 2>&1
mark read_t7_rc_$?
save
mark DONE
touch $R/DONE
selfstop done
sleep infinity
