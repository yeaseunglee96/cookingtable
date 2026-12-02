#!/usr/bin/env bash
# S15P31E109-494 LoRA 판독의 서버 묶기 Pod. 볼륨의 s15p31e109-435/day10/ 아래에만 쓴다. 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제.
set -u
R=/workspace/s15p31e109-435
D=$R/day10
L=$D/logs; O=$D/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/s15/day10/w
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/runs/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-30} * 60 )); selfstop watchdog ) &
mark start
mkdir -p $W/runs /root/hf/hub
cp -r $D/code/. $W/
python -m pip install -q uv > /dev/null 2>&1
timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 huggingface_hub ninja" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1
cd $W
for r in 2b_lora 2b_base9; do
  timeout 900 python group_vllm.py --model Qwen/Qwen3.5-2B --revision 15852e8c16360a2fea060d615a32b45270f8a8fc --reader $r --prompts group_prompts.json --out runs/group_server/$r > "$L/group_$r.log" 2>&1
  mark group_${r}_rc_$?
  save
done
mark DONE
selfstop done
sleep infinity
