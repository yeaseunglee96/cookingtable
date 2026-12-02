#!/usr/bin/env bash
# 마디 4-11 포드 하나의 전체 일. 볼륨 s15p31e109-711-27b-quant/<POD>/ 아래에만 쓴다.
# 읽기만: 입력 사진 s15p31e109-701-apifree/data.tar, bf16 27B hf-435/. 양자화 판은 Hugging Face에서 포드 디스크로 받는다(판 고정).
# 환경 변수: POD(포드 이름표), PLAN("판:방식,판:방식,..."), LIMIT_MIN(이 시간이 지나면 스스로 삭제).
#   판: bf16 | fp8 | gptq4 | awq4      방식: mem(KV 6GiB로 묶고 긴 영상 2편) | full(4-7과 같은 설정, 23편 seq+conc) | fit(full 설정, 긴 영상 1편) | fullif(fit이 됐으면 full)
# 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-711-27b-quant; P=$R/$POD; L=$P/logs; mkdir -p $L /root/out /root/data /root/m
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
T=$L/timings.tsv
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$P/out"; (cd /root/out && tar -cf - . | tar -xf - -C "$P/out"); sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
nvidia-smi --query-gpu=timestamp,memory.used,memory.total,utilization.gpu --format=csv,noheader -lms 2000 >> "$L/gpu_mem.csv" 2>/dev/null &
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1
echo "$PLAN" > "$L/plan.txt"; mark start
W=/root/code; mkdir -p $W; cp -r $R/code/. $W/
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv-vllm && VIRTUAL_ENV=/root/venv-vllm uv pip install -q vllm==0.33.0 pillow"; echo "rc=$?" ) > "$L/pip_vllm.log" 2>&1 &
PV=$!
timeout 600 bash -c "uv venv -q /root/venv-hf && VIRTUAL_ENV=/root/venv-hf uv pip install -q huggingface_hub" > "$L/pip_hf.log" 2>&1; mark pip_hf_rc_$?
declare -A REPO=( [fp8]="Qwen/Qwen3.5-27B-FP8" [gptq4]="Qwen/Qwen3.5-27B-GPTQ-Int4" [awq4]="cyankiwi/Qwen3.5-27B-AWQ-4bit" )
declare -A REV=( [fp8]="97f5941bf617e31c5e237364a8602ce3f03a551a" [gptq4]="8f0c09f227ae570e79617c6d9172b59df9c16081" [awq4]="9d8d63632afafe90bdfcb70164d3e2a0955619f7" )
fetch() {  # $1 = 판. 끝나면 /root/m/<판>.ok
  if [ "$1" = bf16 ]; then
    cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654 /root/m/bf16 && touch /root/m/bf16.ok
  else
    HF_HUB_DISABLE_TELEMETRY=1 /root/venv-hf/bin/python -c "import sys; from huggingface_hub import snapshot_download as s; s(sys.argv[1], revision=sys.argv[2], local_dir=sys.argv[3])" \
      "${REPO[$1]}" "${REV[$1]}" /root/m/$1 && touch /root/m/$1.ok
  fi
}
for v in $(echo "$PLAN" | tr "," "\n" | cut -d: -f1 | awk '!s[$0]++'); do ( fetch $v > "$L/fetch_$v.log" 2>&1; echo "rc=$?" >> "$L/fetch_$v.log" ) & done
tar -xf /workspace/s15p31e109-701-apifree/data.tar -C /root/data; mark data_rc_$?
wait $PV; mark pip_vllm_done; cat "$L/pip_vllm.log"
export PATH=/root/venv-vllm/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm)==" > "$L/versions.txt"
LONG2=sha256-aa528944a4a3,sha256-d9d173a08b13; LONG1=sha256-aa528944a4a3
VP=""
serve() {  # $1 = 걸음 이름, $2 = 판, 나머지 = vllm 메모리 인자. 뜨면 0
  for i in $(seq 1 900); do [ -f /root/m/$2.ok ] && break; sleep 2; done
  [ -f /root/m/$2.ok ] || { mark "$1_no_model"; return 1; }
  local tag=$1 mv=$2; shift 2
  echo "vllm serve /root/m/<판> --served-model-name q27 --port 8100 --limit-mm-per-prompt {\"image\":16} --seed 0 --max-num-seqs 32 --generation-config vllm $*" >> "$L/cmd_$tag.txt"
  vllm serve /root/m/$mv --served-model-name q27 --port 8100 --limit-mm-per-prompt '{"image":16}' --seed 0 --max-num-seqs 32 --generation-config vllm "$@" >> "$L/vllm_$tag.log" 2>&1 &
  VP=$!; mark "${tag}_serve_start"
  for i in $(seq 1 900); do
    curl -sf localhost:8100/health >/dev/null && { mark "${tag}_ready"; nvidia-smi --query-gpu=memory.used --format=csv,noheader > "$L/${tag}_after_load.txt"; return 0; }
    kill -0 $VP 2>/dev/null || { mark "${tag}_vllm_died"; return 1; }
    sleep 2
  done
  mark "${tag}_ready_timeout"; return 1
}
stopserve() { [ -n "$VP" ] && { kill $VP 2>/dev/null; sleep 3; pkill -f "vllm serve" 2>/dev/null; wait $VP 2>/dev/null; }; VP=""; sleep 8; }
runset() {  # $1 = 걸음 이름, $2 = phases, $3 = 영상(빈 값이면 23편)
  mark "$1_run_start"; python $W/run_711.py --data /root/data --out /root/out/$1 --phases $2 ${3:+--videos $3} > "$L/run_$1.log" 2>&1; mark "$1_run_rc_$?"; save
}
FULL_OPTS=("--gpu-memory-utilization 0.9 --max-model-len 65536" "--gpu-memory-utilization 0.95 --max-model-len 65536" "--gpu-memory-utilization 0.95 --max-model-len 49152")
serve_full() {  # $1 = 걸음 이름. 4-7 설정부터, 안 뜨면 차례로 물러선다
  local k=0
  for o in "${FULL_OPTS[@]}"; do k=$((k+1)); serve "$1_try$k" $V $o && { echo "$o" > "$L/$1_opts.txt"; return 0; }; stopserve; done
  return 1
}
for step in $(echo "$PLAN" | tr "," " "); do
  V=${step%%:*}; M=${step##*:}; S=${V}_$M
  case $M in
    mem)  { serve $S $V --kv-cache-memory-bytes 6442450944 --max-model-len 65536 || { stopserve; serve ${S}_util07 $V --gpu-memory-utilization 0.7 --max-model-len 65536; }; } && runset $S seq $LONG2 ;;
    full) serve_full $S && { runset $S seq ""; runset $S conc ""; } ;;
    fit)  serve_full $S && { runset $S seq $LONG1; ls /root/out/$S/seq/*.json >/dev/null 2>&1 && grep -q '"complete": true' /root/out/$S/seq/*.json && touch $P/FIT_${V}_OK; } ;;
    fullif) [ -f $P/FIT_${V}_OK ] && serve_full $S && { runset $S seq ""; runset $S conc ""; } ;;
  esac
  stopserve; mark "${S}_done"
done
save; touch $P/DONE; mark DONE
selfstop done
sleep infinity
