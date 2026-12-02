#!/usr/bin/env bash
# 마디 4-7 (나) 27B 길 포드. 볼륨 s15p31e109-701-apifree/ 아래에만 쓴다. 영상(s15p31e109-697-holdout/videos)·27B(hf-435)는 읽기만.
# 하는 일: (1) 입력 사진·묶음 사진을 만들거나(먼저 뜬 포드) 볼륨에서 받는다 (2) Qwen3.5-27B를 vLLM으로 띄운다 (3) run_pod.py --path b
# 끝나거나 LIMIT_MIN분(기본 150)이 지나면 스스로 삭제.
set -u
L=/workspace/s15p31e109-701-apifree/logs_b; OUTN=out_b
source /workspace/s15p31e109-701-apifree/code/common.sh
mark start
W=/root/code; mkdir -p $W /root/out_b /root/data; cp -r $R/code/. $W/
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PV=$!
( mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654 /root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
timeout 900 bash -c "uv venv -q /root/venv-prep && VIRTUAL_ENV=/root/venv-prep uv pip install -q imageio-ffmpeg==0.8.1 pillow" > "$L/pip_prep.log" 2>&1; mark pip_prep_rc_$?
frames /root/venv-prep/bin/python || { mark frames_failed; selfstop frames_failed; sleep infinity; }
wait $PV; mark pip_vllm_done; wait $PC; mark copy27_done; df -h /root > "$L/df.txt"
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
M=/root/hf/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654
CMD="vllm serve $M --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm"
echo "$CMD" > "$L/cmd_q27.txt"
vllm serve $M --served-model-name q27 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_q27.log" 2>&1 &
VP=$!
for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 2; done
mark q27_ready
python $W/run_pod.py --path b --data /root/data --out /root/out_b > "$L/run.log" 2>&1; mark run_rc_$?
save; touch $R/DONE_B; mark DONE
selfstop done
sleep infinity
