#!/usr/bin/env bash
# 501 등록 H: 학습 없이 대상 이름 확률을 저장하는 판독(read_lp.py). a0f·g1 어댑터, 3초 448px.
# 볼륨의 s15p31e109-501h/ 아래에만 쓴다. 자동 삭제. 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-501h}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/501h
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O"; (cd $W/out && tar --exclude='merged_ep*' --exclude='opt.pt' -cf - . | tar -xf - -C "$O"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-501e/out/a0f/ckpt_ep2 /root/a0f
cp -r /workspace/s15p31e109-501g/out/g1/ckpt_final /root/g1
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
for a in a0f g1; do
  FRAMES_MANIFEST=$W/ek_manifest.json timeout 1500 python read_lp.py --manifest ek_manifest.json --lora /root/$a --arm ${a}_lp --out out/read_${a}_lp > "$L/read_${a}_lp.log" 2>&1
  mark read_${a}_lp_rc_$?
  save
done
mark DONE
touch $R/DONE
selfstop done
sleep infinity
