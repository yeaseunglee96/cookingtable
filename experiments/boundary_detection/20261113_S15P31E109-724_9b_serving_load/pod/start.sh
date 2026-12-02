#!/usr/bin/env bash
# 마디 4-17 포드 하나. 볼륨 s15p31e109-724-9b-load/ 아래에만 쓴다. 입력 사진(s15p31e109-701-apifree/data.tar)은 읽기만.
# 4-13 start_s.sh와 같은 설치(vLLM 0.33.0)·같은 서버 인자로 Qwen3.5-9B(고정 판)를 띄우고 run_724.py를 PHASES대로 돌린다.
# 모델 파일: 볼륨 hf/에 없으면(첫 포드) Hugging Face에서 볼륨으로 받고 MODEL_OK를 만든다. 있으면 볼륨에서 포드 디스크로 복사한다.
# 준비 시간 기록: 컨테이너 시작(start), 모델 복사 끝, vLLM 설치 끝, 서버 응답(q9_ready), 첫 짧은 요청 답(first_answer). 포드 생성 시각은 실행기가 적는다.
# 환경 변수: POD(이름표), PHASES(run_724.py 단계), LIMIT_MIN. 끝나거나 LIMIT_MIN이 지나면 스스로 삭제. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-724-9b-load; P=$R/$POD; L=$P/logs; mkdir -p $L /root/out /root/data /root/hf
REPO=Qwen/Qwen3.5-9B; REV=c202236235762e1c871ad0ccb60c8ee5ba337b9a
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
T=$L/timings.tsv
mark() { echo -e "$(date -u +%s.%N | cut -c1-14)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
mark start
save() { mkdir -p "$P/out"; (cd /root/out && tar -cf - . | tar -xf - -C "$P/out"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-180} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do echo "$(date -u +%s),$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader 2>/dev/null)" >> "$L/gpu_mem.log"; done ) &
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; echo "$PHASES" > "$L/phases.txt"
W=/root/code; mkdir -p $W; cp -r $R/code/. $W/
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PV=$!
SN=hub/models--Qwen--Qwen3.5-9B/snapshots/$REV
if [ ! -f $R/MODEL_OK ] && mkdir $R/model_lock 2>/dev/null; then
  mark model_download_start
  timeout 600 bash -c "uv venv -q /root/venv-dl && VIRTUAL_ENV=/root/venv-dl uv pip install -q 'huggingface_hub[hf_transfer]'" > "$L/pip_dl.log" 2>&1
  ( HF_HUB_ENABLE_HF_TRANSFER=1 HF_HOME=$R/hf timeout 2400 /root/venv-dl/bin/python -c "import sys; from huggingface_hub import snapshot_download as s; print(s(sys.argv[1], revision=sys.argv[2]))" $REPO $REV; echo "rc=$?" ) > "$L/dl.log" 2>&1
  grep -q "rc=0" "$L/dl.log" && touch $R/MODEL_OK; mark model_download_done
else
  for i in $(seq 1 1200); do [ -f $R/MODEL_OK ] && break; sleep 3; done
fi
mkdir -p /root/hf/hub/models--Qwen--Qwen3.5-9B/snapshots && cp -rL $R/hf/$SN /root/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/ && mark model_copy_done || mark model_copy_failed
tar -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
wait $PV; mark pip_vllm_done
VIRTUAL_ENV=/root/venv-vllm uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
export VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
M=/root/hf/$SN
echo "vllm serve $M --served-model-name q9 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_q9.txt"
mark q9_serve_start
/root/venv-vllm/bin/vllm serve $M --served-model-name q9 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_q9.log" 2>&1 &
VP=$!
for i in $(seq 1 900); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 1; done
mark q9_ready
curl -s localhost:8100/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"q9","messages":[{"role":"user","content":"Say OK."}],"max_tokens":8,"temperature":0,"chat_template_kwargs":{"enable_thinking":false}}' > "$L/first_answer.json" 2>&1; mark first_answer_rc_$?
timeout 9000 /root/venv-vllm/bin/python $W/run_724.py --data /root/data --out /root/out --phases "$PHASES" > "$L/run.log" 2>&1; mark run_rc_$?
save; touch $P/DONE; mark DONE
selfstop done
sleep infinity
