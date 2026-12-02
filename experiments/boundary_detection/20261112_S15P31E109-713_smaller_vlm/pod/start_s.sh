#!/usr/bin/env bash
# 마디 4-13 포드. 볼륨 s15p31e109-713-smallvlm/ 아래에만 쓴다. 입력 사진(s15p31e109-701-apifree/data.tar)은 읽기만.
# 하는 일: (1) vLLM 0.33.0(마디 4-7과 같은 판)과 받기 도구 설치, 후보 모델 셋을 포드 디스크(/root/hf)에 고정 판으로 받기
#          (2) 후보마다 vLLM을 4-7의 27B와 같은 인자로 띄우고 run_small.py(seq → conc) → 끄고 다음 후보
#          (3) 0.33.0이 모델을 못 올리면 그 후보만 최신 vLLM(별도 venv)으로 한 번 더 시도
# 포드마다 MODELS(띄울 후보 꼬리표, 공백으로 구분)와 TAG(로그·결과 폴더 꼬리표)를 환경 변수로 받는다.
# 끝나거나 LIMIT_MIN분(기본 240)이 지나면 스스로 삭제. 키·토큰은 다루지 않는다(공개 모델, 로그인 없이 받음).
set -u
R=/workspace/s15p31e109-713-smallvlm; TAG=${TAG:-all}; L=$R/logs_$TAG; OUTN=out
MODELS=${MODELS:-q9 g26 qvl8}
declare -A REPO=([q9]=Qwen/Qwen3.5-9B [g26]=google/gemma-4-26B-A4B-it [qvl8]=Qwen/Qwen3-VL-8B-Instruct)
declare -A REV=([q9]=c202236235762e1c871ad0ccb60c8ee5ba337b9a [g26]=4d7ae4984b7db7de8f8457170b3f1a419ee76d52 [qvl8]=0c351dd01ed87e9c1b53cbc748cba10e6187ff3b)
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mkdir -p "$L"; T=$L/timings.tsv
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/$OUTN"; (cd /root/$OUTN 2>/dev/null && tar -cf - . | tar -xf - -C "$R/$OUTN"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-240} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do echo "$(date -u +%s),$(nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader 2>/dev/null)" >> "$L/gpu_mem.log"; done ) &
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
nproc > "$L/nproc.txt"; which runpodctl > "$L/runpodctl.txt" 2>&1; df -h /root > "$L/df_start.txt"
mark start
W=/root/code; mkdir -p $W /root/out /root/data /root/hf; cp -r $R/code/. $W/
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PV=$!
timeout 600 bash -c "uv venv -q /root/venv-dl && VIRTUAL_ENV=/root/venv-dl uv pip install -q 'huggingface_hub[hf_transfer]'" > "$L/pip_dl.log" 2>&1; mark pip_dl_rc_$?
dl() {  # $1 = 저장소, $2 = 고정 판(커밋)
  ( HF_HUB_ENABLE_HF_TRANSFER=1 HF_HOME=/root/hf timeout 2400 /root/venv-dl/bin/python -c "import sys; from huggingface_hub import snapshot_download as s; print(s(sys.argv[1], revision=sys.argv[2]))" "$1" "$2"; echo "rc=$?" ) > "$L/dl_$(echo $1 | tr / _).log" 2>&1
}
DP=""; for K in $MODELS; do dl ${REPO[$K]} ${REV[$K]} & DP="$DP $!"; done
tar -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
wait $PV; mark pip_vllm_done; wait $DP; mark dl_done; df -h /root > "$L/df_dl.txt"
VIRTUAL_ENV=/root/venv-vllm uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
export VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf

serve() {  # $1 = venv, $2 = 고정 판 경로, $3 = 이름, $4 = 로그 꼬리표. 성공하면 0
  echo "$1/bin/vllm serve $2 --served-model-name $3 --port 8100 --max-model-len 65536 --limit-mm-per-prompt {\"image\":16} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" > "$L/cmd_$4.txt"
  $1/bin/vllm serve $2 --served-model-name $3 --port 8100 --max-model-len 65536 --limit-mm-per-prompt '{"image":16}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > "$L/vllm_$4.log" 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && return 0; kill -0 $VP 2>/dev/null || return 1; sleep 2; done
  return 1
}
stopv() { kill $VP 2>/dev/null; sleep 5; pkill -f "vllm serve" 2>/dev/null; for i in $(seq 1 60); do curl -sf localhost:8100/health >/dev/null || break; sleep 2; done; sleep 10; }
latest_venv() {
  [ -x /root/venv-vllm2/bin/vllm ] && return 0
  ( timeout 1500 bash -c "uv venv -q /root/venv-vllm2 && VIRTUAL_ENV=/root/venv-vllm2 uv pip install -q -U vllm pillow"; echo "rc=$?" ) > "$L/pip_vllm2.log" 2>&1
  VIRTUAL_ENV=/root/venv-vllm2 uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions2.txt"
}
snap() { ls -d /root/hf/hub/models--$(echo $1 | sed 's#/#--#')/snapshots/$2 2>/dev/null; }

for K in $MODELS; do
  M=$(snap ${REPO[$K]} ${REV[$K]})
  [ -z "$M" ] && { mark ${K}_no_weights; continue; }
  mark ${K}_serve_start
  if serve /root/venv-vllm "$M" $K $K; then mark ${K}_ready_v033
  else stopv; mark ${K}_v033_failed; latest_venv; mark ${K}_latest_installed
    if serve /root/venv-vllm2 "$M" $K ${K}_latest; then mark ${K}_ready_latest; else stopv; mark ${K}_latest_failed; continue; fi
  fi
  mkdir -p /root/out/$K
  timeout 5400 /root/venv-vllm/bin/python $W/run_small.py --model $K --data /root/data --out /root/out/$K > "$L/run_$K.log" 2>&1; mark ${K}_run_rc_$?
  stopv; save; mark ${K}_done
done
save; touch $R/DONE_$TAG; mark DONE
selfstop done
sleep infinity
