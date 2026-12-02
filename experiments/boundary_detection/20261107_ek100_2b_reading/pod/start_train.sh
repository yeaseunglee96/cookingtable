#!/usr/bin/env bash
# 추가 등록 8: 2B LoRA 추가 학습 2갈래(T1 Luna 라벨, T2 EK100 사람 주석) → 시험 58편 3초 판독. 볼륨의 s15p31e109-ektrain/ 아래에만 쓴다.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-ektrain}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/ektrain
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/out/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/out $W/frames /root/hf/hub
cp -r /workspace/s15p31e109-ek2b/code/. $W/
cp -r $R/code/. $W/
tar -xf /workspace/s15p31e109-ek2b/ek_frames.tar -C $W/frames/
tar -xf $R/train_frames.tar -C $W/frames/
mark copy_frames_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
/root/venv-vllm/bin/python -c "import transformers,peft,vllm,torch;print(transformers.__version__,peft.__version__,vllm.__version__,torch.__version__)" >> "$L/pip_vllm.log" 2>&1
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
cp -r /workspace/s15p31e109-435/day9/out/pod/train/ckpt_ep2 /root/ckpt_ep2
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
export FRAMES_DIR=$W/frames
for arm in t1:train_ek_luna.json t2:train_ek_human.json; do
  n=${arm%%:*}; f=${arm#*:}
  mark train_${n}_start
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=${TRAIN_MIN:-35} timeout 2700 python train_ek.py --windows $f --init /root/ckpt_ep2 --out out/train_$n --lr 5e-5 --epochs 2 > "$L/train_$n.log" 2>&1
  mark train_${n}_rc_$?
  save
done
for ck in t1:1 t1:2 t2:1 t2:2; do
  n=${ck%%:*}; e=${ck#*:}
  [ -d out/train_$n/ckpt_ep$e ] || continue
  echo "{\"${n}ep${e}_e3\": {\"model\": \"lora\", \"every\": 3}}" > arms_$n$e.json
  FRAMES_MANIFEST=$W/ek_manifest.json timeout 900 python read_ek.py --manifest ek_manifest.json --arms arms_$n$e.json --lora out/train_$n/ckpt_ep$e --out out/read_$n$e > "$L/read_$n$e.log" 2>&1
  mark read_${n}${e}_rc_$?
  save
done
mark DONE
touch $R/DONE
selfstop done
sleep infinity
