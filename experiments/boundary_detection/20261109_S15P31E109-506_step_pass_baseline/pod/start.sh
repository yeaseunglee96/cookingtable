#!/usr/bin/env bash
# 506: 화면 판단기 비교. MODELS 환경 변수의 "이름|저장소|판" 목록을 차례로. 볼륨의 s15p31e109-506*/ 아래에만 쓴다. 자동 삭제. 키·토큰은 다루지 않는다.
set -u
R=${R_DIR:-/workspace/s15p31e109-506}
L=$R/logs; O=$R/out; mkdir -p "$L" "$O"; rm -f "$L/timings.tsv"
T=$L/timings.tsv
W=/root/run/506
mark() { echo -e "$(date -u +%s)\t$1" >> "$T"; echo "[$(date -u +%FT%TZ)] $1"; sync; }
ID=$(tr "\0" "\n" < /proc/1/environ | sed -n "s/^RUNPOD_POD_ID=//p")
selfstop() { mark "self_stop_$1"; sync; sleep 10; runpodctl remove pod "$ID" >> "$L/self_stop.log" 2>&1 || runpodctl stop pod "$ID" >> "$L/self_stop.log" 2>&1; }
( sleep $(( ${LIMIT_MIN:-120} * 60 )); selfstop watchdog ) &
mark start
nvidia-smi -L > "$L/gpu_name.txt" 2>&1; nproc > "$L/cpu_count.txt"
bash $R/code/resource_watch.sh "$L/resource.csv" 2 &
mkdir -p $W/out $W/frames /root/hf
tar -xf /workspace/s15p31e109-506-data/frames72.tar -C $W/frames/
cp /workspace/s15p31e109-506-data/queries.json $W/
mark copy_done
timeout 1200 bash -c "python -m pip install -q uv && uv venv -q /root/venv && VIRTUAL_ENV=/root/venv uv pip install -q vllm==0.33.0 requests" > "$L/pip.log" 2>&1
mark pip_rc_$?
export PATH=/root/venv/bin:$PATH VLLM_USE_FLASHINFER_SAMPLER=0 HF_HOME=/root/hf HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
IFS=';' read -ra LIST <<< "$MODELS"
for m in "${LIST[@]}"; do
  IFS='|' read -r NAME REPO REV <<< "$m"
  python -m vllm.entrypoints.cli.main serve "$REPO" --revision "$REV" --served-model-name "$NAME" --port 8000 --seed 0 --max-model-len 16384 --gpu-memory-utilization ${GPU_UTIL:-0.85} --limit-mm-per-prompt '{"image":8}' > "$L/server_$NAME.log" 2>&1 &
  S=$!
  ok=0; for i in $(seq 1 ${WAIT_ROUNDS:-360}); do curl -sf http://127.0.0.1:8000/health >/dev/null && { ok=1; break; }; kill -0 $S 2>/dev/null || break; sleep 5; done
  mark server_${NAME}_ok_$ok
  if [ "$ok" = 1 ]; then
    timeout ${JUDGE_TIMEOUT:-2700} python $R/code/judge.py --queries $W/queries.json --frames $W/frames --model "$NAME" --out $O/$NAME.jsonl --workers ${WORKERS:-16} --deadline-s ${JUDGE_DEADLINE:-2400} ${IN300:-} > "$L/judge_$NAME.log" 2>&1
    mark judge_${NAME}_rc_$?
  fi
  kill $S; sleep 15; pkill -9 -f "vllm" ; sleep 5; sync
done
mark DONE
touch $R/DONE
selfstop done
sleep infinity
