#!/usr/bin/env bash
# 마디 4-24(S15P31E109-759) 포드. 학습하지 않는다. 볼륨 s15p31e109-759-27b-interval-1s/ 아래에만 쓴다.
# 읽기만: 27B(hf-435), 731 어댑터(s15p31e109-731-27b-grouping/out/train/adapter), 23편 원본 영상(s15p31e109-697-holdout/videos), 701 코드(s15p31e109-701-apifree/code).
# 하는 일: (1) 설치·27B 복사·영상 복사(동시) (2) 1초 간격 사진 뽑기(prep1s.py = 701 prep_frames.py, 간격만 1초)
#   (3) 어댑터 SHA-256 대조 → 합치기(745 merge27.py) (4) 731과 같은 vLLM 설정, 다만 요청당 사진 40장·최대 길이 131072(745 start_serve.sh와 같음)
#   (5) 길 (가): 23편 한 편씩 앱 흐름(판독 → 묶기 → 한국어), max_tokens 32000 (6) 시간이 남으면 길 (다): 같은 사진의 3초 부분집합
#   (7) 결과 저장 → DONE → 스스로 삭제. LIMIT_MIN분이 지나면 지킴이가 저장 후 삭제. 키·토큰은 다루지 않는다.
set -u
R=/workspace/s15p31e109-759-27b-interval-1s
L=$R/logs; mkdir -p "$L" "$R/out"; T=$L/timings.tsv
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
T0=$(date +%s)
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
save() { mkdir -p "$R/out"; for d in out_1s out_3s; do [ -d /root/$d ] && (mkdir -p "$R/out/$d"; cd /root/$d && tar -cf - . | tar -xf - -C "$R/out/$d"); done
         for f in manifest.json check_vs_701.json; do [ -f /root/data1s/$f ] && cp /root/data1s/$f "$R/out/data1s_$f"; done; cp /root/vllm.log "$L/vllm.log" 2>/dev/null; sync; }
selfstop() { mark "self_stop_$1"; save; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-150} * 60 )); selfstop watchdog ) &
( while sleep 60; do save; done ) &
( while sleep 5; do nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> "$L/gpu_mem.log" 2>/dev/null; done ) &
mark start
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv > "$L/gpu.txt" 2>&1; nproc > "$L/nproc.txt"; df -h /root > "$L/df0.txt"
W=/root/code; mkdir -p $W
cp -r /workspace/s15p31e109-701-apifree/code/. $W/; cp -r $R/code/. $W/   # 701 app_flow.py·run_pod.py·prep_frames.py·app_prompts/ 그대로 + 이 마디 코드
sha256sum $W/app_flow.py $W/run_pod.py $W/prep_frames.py $W/app_prompts/* $W/prep1s.py $W/run1s.py $W/merge27.py > "$L/code_sha256.txt"
# (3) 어댑터 대조를 맨 먼저(틀리면 돈 쓰기 전에 멈춘다)
A=/workspace/s15p31e109-731-27b-grouping/out/train/adapter
EXP=9b5c4c5089c86b9d31b91408742a4da5d5fc2de09d26df2738925f7708049a91
GOT=$(sha256sum $A/adapter_model.safetensors 2>/dev/null | cut -d" " -f1)
echo "$GOT  adapter_model.safetensors" > "$L/adapter_sha256.txt"
[ "$GOT" = "$EXP" ] || { mark adapter_sha_mismatch; selfstop adapter_sha_mismatch; sleep infinity; }
mark adapter_sha_ok
# (1) 설치·복사 동시
python -m pip install -q uv imageio-ffmpeg pillow > "$L/pip_sys.log" 2>&1; mark pip_sys_rc_$?
( timeout 1500 bash -c "uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 peft accelerate pillow"; echo "rc=$?";
  timeout 600 bash -c "VIRTUAL_ENV=/root/venv uv pip install -q flash-linear-attention"; echo "fla_rc=$?" ) > "$L/pip.log" 2>&1 &
PV=$!
M=/root/hf/q27
( mkdir -p $M && cp -rL /workspace/hf-435/hub/models--Qwen--Qwen3.5-27B/snapshots/fc05daec18b0a78c049392ed2e771dde82bdf654/. $M/; echo "rc=$?" ) > "$L/copy27.log" 2>&1 &
PC=$!
# (2) 영상을 포드 디스크로 복사한 뒤 1초 사진 뽑기(포드 CPU, 16개 동시)
( mkdir -p /root/videos && cp /workspace/s15p31e109-697-holdout/videos/*.mp4 /root/videos/ && echo copy_rc=$? &&
  python $W/prep1s.py /root/videos $W/selection.json /root/data1s $W/manifest701.json; echo "prep_rc=$?" ) > "$L/prep.log" 2>&1 &
PP=$!
wait $PP; mark prep_done; grep -q "^prep_rc=0" "$L/prep.log" || { selfstop prep_failed; sleep infinity; }
save; rm -rf /root/videos
wait $PV; mark pip_done; wait $PC; mark copy27_done; df -h /root > "$L/df1.txt"
grep -q "^rc=0" "$L/pip.log" || { selfstop pip_failed; sleep infinity; }
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1 HF_HOME=/root/hf
VIRTUAL_ENV=/root/venv uv pip freeze 2>/dev/null | grep -iE "^(torch|transformers|vllm|peft|accelerate|flash-linear-attention)==" > "$L/versions.txt"
python $W/merge27.py --model $M --adapter $A --merged /root/merged > "$L/merge.log" 2>&1; mark merge_rc_$?
[ -f /root/merged/config.json ] || { selfstop merge_failed; sleep infinity; }
rm -rf $M; df -h /root > "$L/df2.txt"
# (4) 731 start.sh와 같은 설정(이름 q27, 포트 8100, 0.9, seed 0, 동시 32, generation-config vllm). 다른 점: 사진 40장, 최대 길이 131072.
CMD="vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 131072 --limit-mm-per-prompt {\"image\":40} --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm"
echo "$CMD" > "$L/cmd_q27.txt"
vllm serve /root/merged --served-model-name q27 --port 8100 --max-model-len 131072 --limit-mm-per-prompt '{"image":40}' --gpu-memory-utilization 0.9 --seed 0 --max-num-seqs 32 --generation-config vllm > /root/vllm.log 2>&1 &
VP=$!
for i in $(seq 1 600); do curl -sf localhost:8100/health >/dev/null && break; kill -0 $VP 2>/dev/null || { mark vllm_died; selfstop vllm_died; sleep infinity; }; sleep 2; done
mark q27_ready
# (5) 길 (가) 1초 간격
python $W/run1s.py --data /root/data1s --out /root/out_1s --max-tokens 32000 > "$L/run_1s.log" 2>&1; mark run1s_rc_$?
save
# (6) 길 (다) 시간이 남으면(시작부터 100분 안): 같은 사진의 3초 부분집합, 731과 같은 max_tokens 16000
EL=$(( ($(date +%s) - T0) / 60 )); mark elapsed_min_$EL
if [ "$EL" -lt 100 ]; then
  python $W/run1s.py --data /root/data1s/every3 --out /root/out_3s --max-tokens 16000 > "$L/run_3s.log" 2>&1; mark run3s_rc_$?
else mark skip_3s; fi
save; touch $R/DONE; mark DONE
selfstop done
sleep infinity
