#!/usr/bin/env bash
# 마디 4-23(S15P31E109-745) 서빙 포드. 학습은 하지 않는다. 볼륨 s15p31e109-745-27b-serve/ 아래에만 쓴다.
# 읽기만: 27B 기본 모델(hf-435), 마디 4-22(S15P31E109-731)가 학습한 어댑터(s15p31e109-731-27b-grouping/out/train/adapter).
# 하는 일: (1) 설치(731 start.sh와 같은 vllm==0.33.0, peft, accelerate, pillow) (2) 27B를 포드 디스크로 복사
#   (3) 어댑터 SHA-256을 731 기록과 대조한 뒤 합치기(merge27.py, 731 train27.py의 합치기 단계 그대로)
#   (4) 731과 같은 vLLM 설정으로 0.0.0.0:8000에 OpenAI 호환 서버. 인증 키는 환경 변수 SERVE_API_KEY에서만 읽는다(파일·로그에 쓰지 않음)
#   (5) 준비되면 볼륨 READY에 시각 기록 (6) LIMIT_MIN분 뒤 스스로 삭제(지킴이)
# 8001번은 8000번으로 그대로 넘기는 TCP 중계다. Runpod HTTP 프록시는 응답을 100초에 끊는데 판독 호출이 최대 120초 걸려(731 기록) 직통 TCP 길을 따로 연다.
set -u
R=/workspace/s15p31e109-745-27b-serve
L=$R/logs${RUN_TAG:+_$RUN_TAG}; mkdir -p "$L"; T=$L/timings.tsv   # RUN_TAG: 두 번째 포드부터 기록 폴더를 나눈다
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
selfstop() { mark "self_stop_$1"; cp /root/vllm.log "$L/vllm.log" 2>/dev/null; sync; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
[ -n "${SERVE_API_KEY:-}" ] || { mark no_api_key; selfstop no_api_key; sleep infinity; }
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; df -h /root > "$L/df0.txt"
W=/root/code; mkdir -p $W; cp -r $R/code/. $W/
# (3) 먼저: 어댑터가 볼륨에 있고 SHA-256이 731 기록(out/adapter_sha256.txt, 저장소 runs/20261113_run1/out/adapter_sha256.txt와 같음)과 같은지
A=/workspace/s15p31e109-731-27b-grouping/out/train/adapter
EXP=9b5c4c5089c86b9d31b91408742a4da5d5fc2de09d26df2738925f7708049a91
GOT=$(sha256sum $A/adapter_model.safetensors 2>/dev/null | cut -d" " -f1)
echo "$GOT  adapter_model.safetensors" > "$L/adapter_sha256.txt"
[ "$GOT" = "$EXP" ] || { mark adapter_sha_mismatch; selfstop adapter_sha_mismatch; sleep infinity; }
mark adapter_sha_ok
python -m pip install -q uv > "$L/pip_uv.log" 2>&1; mark pip_uv_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft accelerate pillow"; echo "rc=$?";
  timeout 600 bash -c "VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention"; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
M=/root/hf/q27
( mkdir -p $M && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654/. $M/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
wait $PV; mark pip_done; wait $PC; mark copy27_done; df -h /root > "$L/df1.txt"
grep -q "^rc=0" "$L/pip.log" || { mark pip_failed; selfstop pip_failed; sleep infinity; }
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
python $W/merge27.py --model $M --adapter $A --merged /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
[ -f /root/merged/config.json ] || { mark merge_failed; selfstop merge_failed; sleep infinity; }
rm -rf $M; df -h /root > "$L/df2.txt"
# (4) 731 start.sh와 같은 설정. 다른 점: 포트 8000·0.0.0.0, 모델 이름 q27-745, --api-key(값은 환경 변수),
#     1초 간격 사진(조율 세션 10:45 지시)을 받으려고 요청당 사진 16→40장, 최대 길이 65536→131072(모델 config.json max_position_embeddings 262144 안).
#     이 두 값으로 vLLM이 뜨지 못하면 731과 똑같은 16장·65536으로 한 번 다시 띄우고 그 사실을 timings에 남긴다.
serve() {  # $1=사진 한도 $2=최대 길이
  echo "vllm serve /root/merged --served-model-name q27-745 --host 0.0.0.0 --port 8000 --api-key <SERVE_API_KEY> --max-model-len $2 --limit-mm-per-prompt {\"image\":$1} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm" >> "$L/cmd_serve.txt"
  vllm serve /root/merged --served-model-name q27-745 --host 0.0.0.0 --port 8000 --api-key "$SERVE_API_KEY" --max-model-len "$2" --limit-mm-per-prompt "{\"image\":$1}" --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm >> /root/vllm.log 2>&1 &
  VP=$!
  for i in $(seq 1 600); do curl -sf localhost:8000/health >/dev/null && return 0; kill -0 $VP 2>/dev/null || return 1; sleep 2; done
  return 1
}
python $W/tcp_relay.py 8001 127.0.0.1 8000 > "$L/relay.log" 2>&1 &
# 15:55 조율 세션 지시(앱 영상 최소 10분): SERVE_TRY에 "사진한도:최대길이"를 큰 것부터 적는다. 앞 값이 안 뜨면 다음 값으로.
# 기본은 첫 포드(15:18)와 같은 "40:131072 16:65536".
try_serve() {  # $@ = "img:len" 목록
  local n=0
  for c in "$@"; do
    n=$((n+1)); img=${c%%:*}; len=${c##*:}
    if serve "$img" "$len"; then mark "serve_img${img}_len${len}"; return 0; fi
    mark "serve_img${img}_len${len}_failed"; cp /root/vllm.log "$L/vllm_fail_${n}_img${img}_len${len}.log"; kill $VP 2>/dev/null; sleep 15; : > /root/vllm.log
  done
  return 1
}
try_serve ${SERVE_TRY:-40:131072 16:65536} || { mark vllm_died; selfstop vllm_died; sleep infinity; }
grep -iE "Maximum concurrency|max_model_len|KV cache|GPU KV" /root/vllm.log > "$L/kv_cache.txt" 2>/dev/null
mark ready
date -u +%FT%TZ > $R/READY; sync
# 다시 띄우기: 볼륨에 RESTART 파일(내용 "사진한도:최대길이 …")을 두면 지금 vLLM을 끄고 그 값으로 다시 띄운다(포드는 지우지 않는다).
while sleep 20; do
  cp /root/vllm.log "$L/vllm.log" 2>/dev/null; sync
  if [ -f $R/RESTART ]; then
    REQ=$(cat $R/RESTART); rm -f $R/RESTART $R/READY; mark "restart_requested $REQ"; kill $VP 2>/dev/null; sleep 15; : > /root/vllm.log
    try_serve $REQ || { mark vllm_died; selfstop vllm_died; sleep infinity; }
    grep -iE "Maximum concurrency|max_model_len|KV cache|GPU KV" /root/vllm.log > "$L/kv_cache.txt" 2>/dev/null
    mark ready; date -u +%FT%TZ > $R/READY; sync
  elif ! kill -0 $VP 2>/dev/null; then
    mark vllm_exited; selfstop vllm_exited; sleep infinity
  fi
done
