#!/usr/bin/env bash
# S15P31E109-483 겹쳐 읽기 시험 Pod(RTX 4090). 볼륨의 s15p31e109-435/day6/ 아래에만 쓴다.
# 끝나거나 LIMIT_MIN분이 지나면 스스로 삭제(실패 시 정지). 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-435
D=$R/day6
L=$D/logs; O=$D/out; mkdir -p "$L" "$O"
T=$L/timings.tsv
W=/root/run/s15/day6/w
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
save() { cp -r $W/day6_overlap/runs/. "$O/" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-40} * 60 )); selfstop watchdog ) &
mark start_$(date -u +%H%M)
mkdir -p $W /root/hf/hub $W/day6_overlap/runs
cp -r $D/code/. $W/
cp -r $R/day1/frames $W/frames; cp $R/day1/frames_manifest.json $W/
tar -xf $D/ov_frames.tar -C /root/ && cp -r /root/ov_frames/. $W/frames/   # 새 짧은 클립 8편의 3초 프레임
mark copy_frames_done
python -m pip install -q uv > /dev/null 2>&1
timeout 1200 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 nvidia-ml-py huggingface_hub ninja" > "$L/pip_vllm.log" 2>&1; mark pip_vllm_rc_$?
cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-2B /root/hf/hub/
mark copy_models_done
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
cd $W
export WS=$W HF_HUB_OFFLINE=1 FRAMES_DIR=$W/frames FRAMES_MANIFEST=$W/frames_manifest.json
mark read_start
timeout 1800 /root/venv-vllm/bin/python day6_overlap/read_overlap.py --out day6_overlap/runs/pod > "$L/read.log" 2>&1
mark read_end_rc_$?
save
mark DONE
touch $D/DONE
selfstop done
sleep infinity
