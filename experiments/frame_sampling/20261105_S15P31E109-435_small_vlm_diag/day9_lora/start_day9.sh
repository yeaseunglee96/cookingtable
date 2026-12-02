#!/usr/bin/env bash
# S15P31E109-494 LoRA 증류 1회 Pod(RTX 4090). 볼륨의 s15p31e109-435/day9/ 아래에만 쓴다.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-435
D=$R/day9
L=$D/logs; O=$D/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/s15/day9/w
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { mkdir -p "$O/pod"; cp -r $W/day9_lora/runs/pod/. "$O/pod/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-90} * 60 )); selfstop watchdog ) &
mark start_$(date -u +%H%M)
mkdir -p $W /root/hf/hub $W/day9_lora/runs/pod
cp -r $D/code/. $W/
cp -r $R/day1/frames $W/frames
tar -xf $R/day6/ov_frames.tar -C /root/ && cp -r /root/ov_frames/. $W/frames/
tar -xf $R/day8/day8_frames.tar -C /root/ && cp -rn /root/day8_frames/. $W/frames/
tar -xf $D/day9_frames.tar -C /root/ && cp -rn /root/day9_frames/. $W/frames/
mark copy_frames_done
python -m pip install -q uv > /dev/null 2>&1
timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 nvidia-ml-py huggingface_hub ninja peft accelerate" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
/root/venv-vllm/bin/python -c "import transformers,peft,vllm,torch;print(transformers.__version__,peft.__version__,vllm.__version__,torch.__version__)" >> "$L/pip_vllm.log" 2>&1
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
cd $W
export WS=$W HF_HUB_OFFLINE=1 FRAMES_DIR=$W/frames
mark train_start
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True MAX_TRAIN_MIN=45 timeout 3300 python day9_lora/train_lora.py --out day9_lora/runs/pod/train > "$L/train.log" 2>&1
mark train_rc_$?
save
timeout 1800 python day9_lora/eval_lora.py --train day9_lora/runs/pod/train --out day9_lora/runs/pod/eval > "$L/eval.log" 2>&1
mark eval_rc_$?
save
mark DONE
touch $D/DONE
selfstop done
sleep infinity
